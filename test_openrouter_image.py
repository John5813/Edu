"""OpenRouter rasm provayderi: admin tanlovi, so'rov va zaxira."""
import asyncio
import base64
import io
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("BOT_TOKEN", "1:x")

import httpx
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

import config
from bot.handlers import admin
from database import database as dbmod
from services import together_service as ts


class Message:
    def __init__(self):
        self.edits = []
        self.answers = []
        self.status_edits = []
        self.deleted = False

    async def edit_text(self, text, reply_markup=None):
        self.edits.append((text, reply_markup))

    async def answer(self, text, **kwargs):
        self.answers.append(text)
        parent = self

        class Status:
            async def edit_text(self, text):
                parent.status_edits.append(text)

        return Status()

    async def delete(self):
        self.deleted = True


class Callback:
    def __init__(self, data, user=None):
        self.data = data
        self.from_user = SimpleNamespace(id=user if user is not None else next(iter(config.ADMIN_IDS)))
        self.message = Message()
        self.answers = []

    async def answer(self, text="", **kwargs):
        self.answers.append(text)


class OpenRouterImageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = dbmod.DATABASE_FILE
        dbmod.DATABASE_FILE = os.path.join(self.tmp.name, "test.db")
        await dbmod.init_db()
        self.db = dbmod.Database()
        ts.forget_image_model_choice()
        self.env = patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key",
                                           "AI_INTEGRATIONS_OPENROUTER_API_KEY": "test-key",
                                           "TOGETHER_API_KEY": "test-key"})
        self.env.start()

    async def asyncTearDown(self):
        self.env.stop()
        ts.forget_image_model_choice()
        dbmod.DATABASE_FILE = self.old_db
        self.tmp.cleanup()

    async def test_admin_switch_preserves_models_and_smart_routing(self):
        await self.db.set_image_model("presentation", "flux2_pro")
        cb = Callback("img_provider_set_openrouter")
        await admin.image_provider_set(cb, self.db)
        self.assertEqual(await ts.image_provider(), "openrouter")
        cb = Callback("img_model_target_presentation")
        await admin.image_model_target(cb, self.db)
        buttons = [button for row in cb.message.edits[0][1].inline_keyboard for button in row]
        self.assertEqual(len([b for b in buttons if b.callback_data.startswith("select_img_model_")]), 10)
        self.assertTrue(all(info["price"] in " ".join(b.text for b in buttons)
                            for info in config.OPENROUTER_IMAGE_MODELS.values()))

        with patch.object(ts, "probe_openrouter_image", new=AsyncMock(return_value=True)):
            cb = Callback("select_img_model_presentation_or_qwen_turbo")
            await admin.select_image_model(cb, self.db)
            self.assertTrue(cb.message.deleted)
            self.assertIn("faol", cb.message.status_edits[-1])
            cb = Callback("select_img_model_medical_anatomy_or_riverflow_fast")
            await admin.select_image_model(cb, self.db)
        self.assertEqual((await ts.image_model_chain("presentation"))[0],
                         "openrouter:qwen/qwen-image-2.1-turbo")
        chain = await ts.routed_chain("presentation", "medical_anatomy")
        self.assertEqual(chain[0], "openrouter:sourceful/riverflow-v2.5-fast")
        self.assertTrue(all(model.startswith("openrouter:") for model in chain))

        cb = Callback("img_provider_set_together")
        await admin.image_provider_set(cb, self.db)
        self.assertEqual(await ts.chosen_image_model("presentation"), config.IMAGE_MODELS["flux2_pro"]["id"])
        await admin.image_provider_set(Callback("img_provider_set_openrouter"), self.db)
        self.assertEqual(await ts.chosen_image_model("presentation"), "openrouter:qwen/qwen-image-2.1-turbo")
        await admin.image_provider_set(Callback("img_provider_set_together", user=-1), self.db)
        self.assertEqual(await ts.image_provider(), "openrouter")

    async def test_each_model_uses_images_endpoint_and_saves_response(self):
        calls = []
        buffer = io.BytesIO()
        Image.new("RGB", (2, 2), "blue").save(buffer, format="PNG")
        image = buffer.getvalue()

        def handle(request):
            calls.append(request)
            return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(image).decode()}],
                                             "usage": {"cost": 0.0184}})

        client = httpx.AsyncClient
        with patch.object(ts.httpx, "AsyncClient",
                          side_effect=lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs)):
            service = ts.TogetherImageService()
            for info in config.OPENROUTER_IMAGE_MODELS.values():
                response = await service._call_model("a landscape", "openrouter:" + info["id"], "16:9")
                path = await service._save_response(response, os.path.join(self.tmp.name, "image"))
                with open(path, "rb") as saved:
                    self.assertEqual(saved.read(), image)
                self.assertEqual(ts._response_cost(response), 0.0184)
        self.assertEqual(len(calls), 10)
        for request, info in zip(calls, config.OPENROUTER_IMAGE_MODELS.values()):
            self.assertEqual(str(request.url), "https://openrouter.ai/api/v1/images")
            self.assertEqual(request.headers["authorization"], "Bearer test-key")
            self.assertEqual(json.loads(request.content), {
                "model": info["id"], "prompt": "a landscape", "response_format": "b64_json",
                "n": 1, "aspect_ratio": "16:9", **info.get("request_params", {}),
            })

    async def test_failed_model_uses_only_openrouter_fallback_and_records_cost(self):
        await self.db.set_bot_setting("image_provider", "openrouter")
        await self.db.set_image_model("openrouter_docs", "or_qwen_turbo")
        calls = []
        buffer = io.BytesIO()
        Image.new("RGB", (2, 2), "blue").save(buffer, format="PNG")
        image = base64.b64encode(buffer.getvalue()).decode()

        def handle(request):
            model = json.loads(request.content)["model"]
            calls.append(model)
            if model == config.OPENROUTER_IMAGE_MODELS["or_qwen_turbo"]["id"]:
                return httpx.Response(503, text="unavailable")
            return httpx.Response(200, json={"data": [{"b64_json": image}], "usage": {"cost": 0.014}})

        client = httpx.AsyncClient
        with patch.object(ts.httpx, "AsyncClient",
                          side_effect=lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs)), \
                patch.object(ts.asyncio, "sleep", return_value=None), \
                patch.object(ts, "_count_image") as count:
            service = ts.TogetherImageService()
            path = await service._render("a landscape", "docs", os.path.join(self.tmp.name, "image"))
        self.assertTrue(path)
        self.assertEqual(calls, [config.OPENROUTER_IMAGE_MODELS["or_qwen_turbo"]["id"]] * 2
                         + [config.OPENROUTER_IMAGE_MODELS["or_klein"]["id"]])
        self.assertEqual(count.call_args.args[0], "openrouter:" + config.OPENROUTER_IMAGE_MODELS["or_klein"]["id"])
        self.assertEqual(count.call_args.args[3], 0.014)

    async def test_missing_key_and_failed_probe_do_not_change_settings(self):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "", "AI_INTEGRATIONS_OPENROUTER_API_KEY": ""}):
            cb = Callback("img_provider_set_openrouter")
            await admin.image_provider_set(cb, self.db)
            self.assertEqual(await ts.image_provider(), "together")
            self.assertIn("kaliti", cb.answers[0])

        await admin.image_provider_set(Callback("img_provider_set_openrouter"), self.db)

        with patch.object(ts, "probe_openrouter_image", new=AsyncMock(return_value=False)):
            cb = Callback("select_img_model_docs_or_qwen_turbo")
            await admin.select_image_model(cb, self.db)
        self.assertIsNone(await self.db.get_image_model("openrouter_docs"))
        self.assertIn("sinovdan o'tmadi", cb.message.status_edits[0])
        self.assertFalse(cb.message.deleted)

    async def test_probe_generates_and_validates_actual_images_for_all_models(self):
        content = io.BytesIO()
        Image.new("RGB", (2, 2), "blue").save(content, format="PNG")
        encoded = base64.b64encode(content.getvalue()).decode()
        calls = []

        def handle(request):
            calls.append(json.loads(request.content))
            return httpx.Response(200, json={"data": [{"b64_json": encoded}], "usage": {"cost": 0.015}})

        service = ts.TogetherImageService()
        client = httpx.AsyncClient
        with patch.object(ts, "get_together_service", return_value=service), \
                patch.object(ts, "_count_image") as count, \
                patch.object(ts.httpx, "AsyncClient",
                             side_effect=lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs)):
            for info in config.OPENROUTER_IMAGE_MODELS.values():
                self.assertTrue(await ts.probe_openrouter_image(info["id"]))
        self.assertEqual([body["model"] for body in calls],
                         [info["id"] for info in config.OPENROUTER_IMAGE_MODELS.values()])
        self.assertTrue(all(body["aspect_ratio"] == "1:1" for body in calls))
        self.assertEqual(count.call_count, 10)
        self.assertEqual(count.call_args.args[3], 0.015)

    async def test_new_models_can_be_selected(self):
        await self.db.set_bot_setting("image_provider", "openrouter")
        with patch.object(ts, "probe_openrouter_image", new=AsyncMock(return_value=True)) as probe:
            for key in ("or_recraft_flash", "or_flux3_klein", "or_gpt_image2", "or_seedream_flash"):
                cb = Callback(f"select_img_model_docs_{key}")
                await admin.select_image_model(cb, self.db)
                self.assertIn("faol", cb.message.status_edits[-1])
                self.assertEqual(await self.db.get_image_model("openrouter_docs"), key)
                probe.assert_awaited_with(config.OPENROUTER_IMAGE_MODELS[key]["id"])

    async def test_openrouter_webp_and_jpeg_are_saved_as_png(self):
        service = ts.TogetherImageService()
        for fmt in ("WEBP", "JPEG"):
            source = io.BytesIO()
            Image.new("RGB", (5, 3), "blue").save(source, format=fmt)
            response = SimpleNamespace(
                data=[SimpleNamespace(url=None, b64_json=base64.b64encode(source.getvalue()).decode())],
                normalize_png=True,
            )
            path = await service._save_response(response, os.path.join(self.tmp.name, fmt))
            with Image.open(path) as image:
                self.assertEqual(image.format, "PNG")
                self.assertEqual(image.size, (5, 3))
            slides = Presentation()
            slide = slides.slides.add_slide(slides.slide_layouts[6])
            slide.shapes.add_picture(path, Inches(0), Inches(0))

        source = io.BytesIO()
        Image.new("RGB", (5, 3), "blue").save(source, format="WEBP")
        downloaded = os.path.join(self.tmp.name, "downloaded.png")
        with open(downloaded, "wb") as file:
            file.write(source.getvalue())
        response = SimpleNamespace(
            data=[SimpleNamespace(url="https://example.test/image", b64_json=None)],
            normalize_png=True,
        )
        with patch.object(service, "_download_image", new=AsyncMock(return_value=downloaded)):
            path = await service._save_response(response, "download")
        with Image.open(path) as image:
            self.assertEqual(image.format, "PNG")

    async def test_probe_rejects_bad_image_and_does_not_retry_paid_request(self):
        calls = []

        def handle(request):
            calls.append(request)
            if len(calls) == 1:
                return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(b"bad").decode()}],
                                                 "usage": {"cost": 0.01}})
            if len(calls) == 2:
                return httpx.Response(503, text="unavailable")
            return httpx.Response(200, json=[])

        service = ts.TogetherImageService()
        client = httpx.AsyncClient
        with patch.object(ts, "get_together_service", return_value=service), \
                patch.object(ts, "_count_image"), \
                patch.object(ts.httpx, "AsyncClient",
                             side_effect=lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs)):
            self.assertFalse(await ts.probe_openrouter_image("qwen/qwen-image-2.1-turbo"))
            self.assertFalse(await ts.probe_openrouter_image("qwen/qwen-image-2.1-turbo"))
            self.assertFalse(await ts.probe_openrouter_image("qwen/qwen-image-2.1-turbo"))
        self.assertEqual(len(calls), 3)

    async def test_reselect_and_concurrent_probe(self):
        await self.db.set_bot_setting("image_provider", "openrouter")
        started = asyncio.Event()
        release = asyncio.Event()

        async def probe(model):
            started.set()
            await release.wait()
            return True

        with patch.object(ts, "probe_openrouter_image", probe):
            first = Callback("select_img_model_docs_or_klein")
            task = asyncio.create_task(admin.select_image_model(first, self.db))
            await started.wait()
            second = Callback("select_img_model_docs_or_qwen_turbo")
            await admin.select_image_model(second, self.db)
            self.assertIn("tekshirilmoqda", second.answers[0])
            release.set()
            await task
        self.assertIn("faol", first.message.status_edits[0])
        self.assertEqual(await self.db.get_image_model("openrouter_docs"), "or_klein")

    async def test_openrouter_without_together_key_and_bad_image(self):
        with patch.dict(os.environ, {"TOGETHER_API_KEY": ""}):
            service = ts.TogetherImageService()
            self.assertIsNone(service.client)
            response = SimpleNamespace(data=[SimpleNamespace(url=None, b64_json="invalid!")])
            self.assertIsNone(await service._save_response(response, os.path.join(self.tmp.name, "image")))


if __name__ == "__main__":
    unittest.main()
