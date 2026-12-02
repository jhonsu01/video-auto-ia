# Efectos de sonido

Esta carpeta va vacía en el repo: los sonidos tienen sus propias licencias.

1. Descarga efectos libres (por ejemplo de <https://pixabay.com/sound-effects/> o <https://freesound.org>,
   revisando la licencia de cada uno) y guárdalos aquí como `.mp3` o `.wav`.
2. `execution/sfx_catalog.json` sugiere nombres por categoría (transición, remate, énfasis...). Si tus
   archivos se llaman igual, `pipeline.py finish` los usa solos; si no, edita el catálogo.
3. En una escena: `"sfx_clips": [{"file": "whoosh.mp3", "at": 9.7, "gain": -12}]`.

Ver `python execution/sfx.py --catalogo` y las reglas dentro del catálogo (uno o dos por escena como
mucho, nunca encima de una palabra clave).
