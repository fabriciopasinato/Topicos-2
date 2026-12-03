# Marca Tik-quet

- `manual-de-marca-tik-quet.pdf`: manual de identidad visual (concepto, logo, color, tipografía y aplicaciones, incluido el feed vertical de eventos).
- `logo/`: archivos SVG del logo (principal, horizontal, isotipo, monocromáticas, ícono de app y favicon).
- `fuente/`: scripts que generan los SVG y el manual. Si cambia un color o una medida, editá el script y volvé a generar todo.

## Regenerar

Desde la raíz del repo (necesita Python 3.10+, Playwright con Chromium y conexión para cargar Google Fonts):

```
python docs/marca/fuente/generar_marca.py
python docs/marca/fuente/generar_manual.py
```

`generar_manual.py` también escribe `fuente/manual.html`, la versión HTML del PDF.
