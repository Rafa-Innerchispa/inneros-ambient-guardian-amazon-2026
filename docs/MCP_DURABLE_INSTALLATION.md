# Instalación persistente del MCP de iluminación

El instalador `scripts/install_mcp_lighting_adapter.py` persiste la instalación
en `inneros_core/var/atlas-lighting-mcp/installation.json`. Contiene solo la ruta
y SHA del adaptador, perfil, identidad autorizada y ruta del peer. No contiene
claves, contraseñas ni bearer tokens.

Se mantiene la validación del SHA del gateway administrado. Los releases son
inmutables, con archivos privados; cada aplicación respalda recibo y los tres
overrides propios. Una reinstalación mantiene el mismo release y no reinicia
servicios. El modo plan no escribe.

Con el arranque canónico actualizado en `innerops-agentic-platform`, los tres
overrides de Atlas son redundantes y se retiran selectivamente, preservando los
de OAuth/red. El arranque canónico recupera las cuatro capacidades desde el
recibo persistente. Con core antiguo se mantiene el launcher anterior hasta
completar la actualización: no existe una ventana sin capacidades.

Después de instalar: daemon-reload y ejecutar el refresco canónico del perfil.
El refresco habilita boot persistente, reinicia solo ante cambios y comprueba
readiness. Intel lee el bridge protegido local; AMD reenvía el bearer del owner
al MCP de Intel. No se distribuye la credencial interna de Intel a AMD.

La prueba de persistencia debe usar el conector público y el gateway Alexa tras
sincronizar y reiniciar gradualmente los hosts; no basta con comprobar el PID.
Potencia Kasa, efectos DMX y equipos Nexxt pendientes conservan sus contratos.
