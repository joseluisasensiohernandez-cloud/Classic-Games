# Agente semanal de juegos arcade (100 % gratuito)

Cada viernes a las 16:00 (hora de Madrid) un workflow de GitHub Actions:
1. Elige una mecánica clásica que no se haya usado y pide a Gemini (capa gratuita) un juego nuevo.
2. Valida el código (autocontenido, sin recursos externos, sintaxis JS correcta) y reintenta hasta 3 veces si falla o repite título.
3. Añade el juego a `games.json` y regenera la galería `public/index.html`.
4. Publica `public/` en tu sitio de Netlify.
5. Comprueba que el juego responde online y te envía un correo de confirmación (o de aviso si algo falla).

## Puesta en marcha (una sola vez, ~15 minutos)

### 1. Repositorio
Crea un repositorio en GitHub (público o privado) y sube TODO el contenido de esta carpeta
(incluida la carpeta oculta `.github`). Si usas la web de GitHub: "Add file > Upload files" y arrastra los archivos y carpetas.

### 2. Clave de Gemini (gratis, sin tarjeta)
Entra en https://aistudio.google.com/apikey, crea una clave y guárdala.
Comprueba en AI Studio que el modelo tiene cupo gratuito. Si Google cambia los nombres,
define la variable `GEMINI_MODELS` en `agent.py` o en el workflow (por defecto `gemini-2.5-flash,gemini-2.5-flash-lite`).

### 3. Contraseña de aplicación de Yahoo
En tu cuenta de Yahoo: Seguridad de la cuenta > "Generar contraseña de aplicación". Guarda la contraseña de 16 caracteres.
El correo se envía desde tu propia cuenta de Yahoo hacia ella misma.

### 4. Token y ID de Netlify
- Token: Netlify > User settings > Applications > Personal access tokens > New access token.
- Site ID: tu sitio > Site configuration > Site details > Site ID.

### 5. Secretos en GitHub
Repositorio > Settings > Secrets and variables > Actions > New repository secret. Crea estos cinco:

| Nombre | Valor |
|---|---|
| GEMINI_API_KEY | clave de Gemini |
| YAHOO_USER | jose_luis_asensio@yahoo.es |
| YAHOO_APP_PASSWORD | contraseña de aplicación de Yahoo |
| NETLIFY_AUTH_TOKEN | token de Netlify |
| NETLIFY_SITE_ID | ID del sitio |

### 6. Prueba
Pestaña Actions > "Juego semanal" > Run workflow. En unos minutos debería aparecer un juego nuevo
en https://jovial-squirrel-ceb299.netlify.app y llegarte el correo. Una ejecución manual siempre fuerza un juego nuevo.

## Notas
- La primera publicación sustituye lo que haya ahora en tu sitio por la galería (con 2 juegos ya incluidos).
- GitHub puede retrasar unos minutos las tareas programadas; el script actúa a partir de las 16:00 y solo una vez por viernes.
- Como el workflow guarda un commit cada semana, GitHub no lo desactiva por inactividad.
- Revisa de vez en cuando los juegos generados: son código escrito por una IA.
- Para cambiar el destinatario o la URL: variables `TO_EMAIL` y `SITE_URL` (ver `agent.py`).
