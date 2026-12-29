# Funciones

Inventario de las funciones públicas de cada módulo. Los nombres coinciden con el código.

## Backend

### `backend/server.py`

| Función | Qué hace |
|---|---|
| `menu_pedido(query)` | Lee `?menu=` y devuelve `carta` o `interludio` |
| `menu_url(query)` | Arma la URL legacy; añade `menu=interludio` cuando corresponde |
| `normalizar(path)` | Decodifica la ruta, colapsa barras y pasa a minúsculas |
| `blocked(path)` | Indica si la ruta está en la lista de administración bloqueada |
| `static_file(path)` | Resuelve un archivo servible dentro de `frontend/` o `None` |
| `content_type(path)` | Tipo MIME según la extensión permitida |
| `Handler` | Atiende GET, HEAD, POST, PUT y DELETE |
| `main()` | Carga entorno y sirve en `PORT` (defecto `8080`) |

`Handler` concentra `/health`, `/api/config`, `/api/menu`, `/api/pedidos` y los estáticos. `end_headers` añade siempre las cabeceras de seguridad.

### `backend/menu.py`

| Función | Qué hace |
|---|---|
| `menu_source()` | `legacy` o `platform` |
| `normalizar_menu(menu)` | Acepta solo `carta` e `interludio` |
| `project_public(payload)` | Deja únicamente campos públicos |
| `fetch_legacy_menu(url)` | Lee y proyecta la carta del upstream |
| `platform_catalog_url(menu)` | URL del catálogo, con `?menu=interludio` si aplica |
| `fetch_platform_menu(...)` | Lee el catálogo con Bearer y contexto firmado |
| `fetch_public_menu(...)` | Elige fuente, proyecta y rechaza carta vacía salvo Interludio |
| `fetch_public_menu_legacy(url)` | Alias de `fetch_legacy_menu` |

`MenuUpstreamError` señala fuente caída o carta vacía.

### `backend/orders.py`

| Función | Qué hace |
|---|---|
| `enabled()` | `ORDERS_ENABLED=1` |
| `create_order(...)` | Valida clave y cuerpo, verifica Turnstile y reenvía el alta |
| `get_order(token)` | Seguimiento por token opaco |
| `get_pickup_qr(token)` | SVG del código de retiro |

Si la plataforma no responde, las tres devuelven `503` y el mensaje de que no se guardó nada.

### `backend/client_context.py`

| Función | Qué hace |
|---|---|
| `extraer_ip(...)` | IP real del visitante |
| `extraer(...)` | IP y geodatos de Cloudflare |
| `cabeceras_firmadas(...)` | Cabeceras `X-Fadwa-Client-*` y, si hay secreto, `X-Fadwa-Edge` |
| `edge_autorizado(...)` | Comprueba el bloqueo de origen |
| `turnstile_site_key()` | Clave pública o cadena vacía |
| `turnstile_activo()` | Hay clave secreta |
| `verificar_turnstile(...)` | Valida el token contra Cloudflare |

### `backend/ratelimit.py`

| Función | Qué hace |
|---|---|
| `Ventana.permitir_con_espera(clave)` | Admite o rechaza y dice cuántos segundos faltan |
| `Ventana.permitir(clave)` | Versión booleana |
| `ip_cliente(...)` | IP para el límite |
| `desde_entorno()` | Ventana de pedidos |
| `menu_desde_entorno()` | Ventana de carta |

### `backend/seguridad.py`

| Función | Qué hace |
|---|---|
| `cabeceras(https)` | Lista de cabeceras; suma HSTS sobre HTTPS y orígenes de Turnstile si hay clave pública |

### `backend/health.py`

| Función | Qué hace |
|---|---|
| `health()` | `{ status, service, version, catalog }` |

### `backend/entorno.py`

| Función | Qué hace |
|---|---|
| `candidatos(...)` | Busca `.env` hacia la raíz del workspace |
| `parsear(texto)` | Lee `KEY=VALUE` sin exponer secretos |
| `cargar(...)` | Completa variables faltantes; no pisa las reales; no carga en Railway ni CI |
| `url_pruebas(...)` | URL de Postgres de prueba, si existe |

## Frontend

### `frontend/carta.js`

| Función | Qué hace |
|---|---|
| `updateActiveCategory()` | Marca la categoría visible |
| `refresh()` | Pide `/api/menu`. Si la carta llega vacía, lanza error y conserva lo visible. Si hay productos, redibuja y, cuando se puede pedir, actualiza el catálogo del carrito |

### `frontend/interludio.js`

| Función | Qué hace |
|---|---|
| `updateActiveSection()` | Marca la sección visible y desplaza los chips en móvil |
| `refresh()` | Pide `/api/menu?menu=interludio`. Si la respuesta llega sin productos y ya hay platos, conserva el menú y muestra el aviso de reintento |

### `frontend/pedido.js`

| Función | Qué hace |
|---|---|
| `iniciarPedido(refrescar)` | Lee `/api/config` y monta el panel si los pedidos están activos |
| `actualizarCatalogo(menu)` | Indexa productos pedibles |
| `enviar()` | Valida datos, arma el cuerpo y hace `POST /api/pedidos` |
| `consultar(token)` / `seguir(token)` | Sigue el estado cada 15 s |
| `mostrarConfirmacion(...)` | Muestra total, espera de pago, código y QR |

### `frontend/shared/pedido-logic.js`

Lógica pura, sin DOM. El navegador no calcula el total.

| Función | Qué hace |
|---|---|
| `nuevaClave()` | `Idempotency-Key` del envío |
| `claveLinea` / `parsearLinea` | Identifica producto y variante en el carrito |
| `agregar` / `quitar` / `cantidadTotal` | Carrito en memoria; máximo 30 líneas y 20 unidades |
| `qrDeQuery(search)` | Token opaco de `?m=` |
| `pinValido(pin)` | PIN de 4 dígitos |
| `normalizarCelular` / `celularValido` / `formatearCelular` | Celular chileno a `+569XXXXXXXX` |
| `nombreValido(nombre)` | Nombre no vacío |
| `armarCuerpo(...)` | JSON del pedido |
| `claveParaCuerpo(...)` | Reutiliza la clave solo si el cuerpo no cambió |
| `interpretar(status, body)` | Traduce la respuesta a un mensaje de pantalla |
| `tokenDeHash(hash)` | Token de `#pedido=` |
| `codigoRetiroVisible(...)` | Código mostrable solo si el pago no está pendiente |
| `esperandoPago(...)` | Hay que esperar confirmación de pago |
| `etiquetaEstado(status)` | Texto en español del estado |

### `frontend/shared/render.js`

| Función | Qué hace |
|---|---|
| `escape` / `money` | Texto seguro y precio en pesos chilenos |
| `renderNav` / `renderSections` | Carta comercial, con botones de pedido si corresponde |
| `renderInterludioNav` / `renderInterludioSections` | Menú Interludio |

### `frontend/eventos.js`

| Función | Qué hace |
|---|---|
| `normalizarDatos(datos)` | Valida y limpia el JSON de eventos |
| `cargar()` | Intenta `/api/eventos`; si no está, usa `/eventos.json` y pinta próximos y pasados |

Las portadas solo aceptan rutas locales `img/...`. Los enlaces de Instagram solo aceptan `https://instagram.com/...` o `https://www.instagram.com/...`.

## Pruebas

| Archivo | Cubre |
|---|---|
| `tests/test_seguridad.py` | Cabeceras, archivos servibles, carta vacía, Interludio vacío |
| `tests/test_menu.py` | Fuentes, proyección, separación carta / Interludio |
| `tests/test_orders.py` | Reenvío, errores y QR |
| `tests/test_pedido_ui.py` | Configuración y textos de la pantalla de pedido |
| `tests/test_eventos.py` | Página y JSON de Eventos |
| `tests/test_contract_matrix.py` | Fixtures contra el OpenAPI fijado |
| `tests/test_client_context.py` | IP, firma, origen y Turnstile |
| `tests/test_ratelimit.py` | Ventanas por IP |
| `tests/test_entorno.py` | Carga del `.env` |
| `tests/test_version.py` | `VERSION` y `/health` |
| `tests/test_skeleton.py` | Arranque mínimo del servidor |
