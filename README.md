# medlib-assets

Image files for the medical image library (`data/medlib/atlas3d.json` on main).
The bot downloads each file once, stores it in its private archive and keeps only the catalog.

`atlas3d/` — renders (male and female bodies, up to 6 angles each) of the 3D anatomy atlas: BodyParts3D (DBCLS, CC BY 4.0),
Z-Anatomy (CC BY-SA 4.0) and our own models. Per-image credit and license are in the manifest.

`models3d/` — renders of human-body and medical models from our 3D catalog (Sketchfab via Objaverse,
CC BY 4.0 / CC0). Each image's author and license are in `data/medlib/models3d.json`.
