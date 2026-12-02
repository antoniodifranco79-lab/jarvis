# Third-party notices

## MediaPipe canonical face model

Aurora's realistic face (web/aurora-claude.html, `MP_V` / `MP_F`) is built from the
canonical face model of MediaPipe:
https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/modules/face_geometry/data/canonical_face_model.obj

Copyright Google LLC. Licensed under the Apache License, Version 2.0 (see
`mediapipe-LICENSE.txt` in this folder). Changes made for Aurora: eye and mouth
openings cut, proportions reshaped, Loop subdivision, animation weights, shading.

## three.js, Mermaid, math.js, MathJax, pdf.js

Loaded at runtime from public CDNs under their own licenses (MIT or Apache 2.0).

## Blender Studio Human Base Meshes

Aurora's default face (the six frames in `web/aurora-face.webp`, embedded in
web/aurora-claude.html as `window.AURORA_FACE`) is rendered with Blender from the
`GEO-body_female_realistic` mesh and its eyes in Blender Studio's Human Base Meshes
bundle v1.4.1 (https://download.blender.org/demo/asset-bundles/human-base-meshes/),
released under Creative Commons CC0. Changes made for Aurora: skin, lip, brow and eye
colours, procedural hair, clothing, mouth and eyelid poses (scripts/blender/aurora_face.py).

## Fonts of the sales site

Literata and Public Sans in web/sito/fonts, under the SIL Open Font License 1.1
(full text in web/sito/fonts/LICENSE.txt).
