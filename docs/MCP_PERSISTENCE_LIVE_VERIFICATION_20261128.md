# MCP persistente — verificación real del 28 de noviembre de 2026

Hora local: Ecuador, UTC−5. Corrección de core en PR #302 de
`innerops-agentic-platform`, commit `d8f630fb227a324e6f98de0131f9eed8177cba98`.
Instalación durable de Atlas en PR #140, commit
`a8010a1b227e637f27397b047970955bd547e7bb`. Ambos CI de main aprobados.

## Qué se corrigió

La iluminación dependía de tres overrides locales y de un launcher alternativo.
Al faltar esos archivos, el launcher canónico no registraba las capacidades.
AMD también estaba deshabilitado para boot. El arranque oficial ahora carga una
instalación persistente, verifica su SHA/propietario y conserva owner/peer sin
copiar secretos. Se retiraron solo los tres overrides de Atlas; OAuth/red ajenos
permanecieron. El refresco habilita boot y no reinicia MCP si nada cambió.

El timer de cinco minutos sí reiniciaba los MCP innecesariamente. Los ciclos
observados con inotify conservaron los archivos: el proceso que originalmente
los eliminó no quedó identificado; no se atribuye un borrado sin evidencia.
La nueva ruta de arranque ya no depende de que existan dichos overrides.

## Pruebas completadas

- 21 pruebas offline de persistencia/seguridad y 50 pruebas de iluminación.
- Sincronización real Intel → AMD desde main, con ambos MCP activos.
- Reinicio físico de AMD a las 22:55: identificador de boot cambió; MCP levantó
  automáticamente, habilitado, sin overrides Atlas y sin recuperar credenciales.
- Reinicio físico de Intel a las 22:57: identificador de boot cambió; MCP,
  gateway Alexa, backend Atlas, DMX y Home Assistant volvieron automáticamente.
- Home Assistant necesitó su tiempo normal de carga; a las 22:58 la API devolvió
  las seis tomas disponibles. No se cambió ni reintrodujo una clave.
- Nueva sincronización a las 22:59: `restarted=false` en ambos MCP, mismos PID
  de después del boot y mismo código desplegado.
- MCP público, misma cuenta vinculada: 25 tools; cuatro capacidades de luces.
  `lighting.status.v1`: `exec_22031c1c7d47`, peer `exec_6ee3d9158093`.
- Control autenticado por MCP: `exec_a2ced9d6e0e7`, peer
  `exec_be01ed124c7b`; esfera Disco ya apagada, verificado `changed=false`.
- Gateway Alexa HTTP 200 y su backend ejecutó la misma orden de apagado sin
  modificar el estado ni enviar un comando DMX. Cuatro tachos encendidos,
  esferas LED/Disco apagadas; motor DMX accesible.

## Hallazgo adicional de Alexa

La simulación oficial de Amazon en inglés interpretó «turn off the disco sphere»
como energía: faltaban `disco sphere` y `led sphere` en el vocabulario del modelo,
aunque el backend ya aceptaba esos nombres. Se añaden como sinónimos exactos y
se incluyen artículos ingleses en los samples de encendido/apagado. El cambio
preserva todos los intents de autorización, diálogo, PIN y funciones de Muse.
La publicación debe aplicar solo ese delta sobre el modelo actual de Amazon,
con backup y eTag, y comprobar build + simulación completa antes del cierre.

Las simulaciones oficiales prueban el servicio de Amazon y el endpoint público;
no equivalen a una prueba acústica realizada delante del Echo.
Nexxt pendiente y la calibración física de Plantas no se declaran resueltos aquí.
