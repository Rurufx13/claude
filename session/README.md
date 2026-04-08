# session/

## cookies.txt
Raw cookies from 22bet DevTools. **NEVER commit this file.**

### Cómo obtener cookies frescas
1. Abre Brave/Chrome con **datos móviles** (22bet bloqueado en España por redes domésticas)
2. Cierra sesión en 22bet completamente
3. Vuelve a hacer login (con captcha)
4. `F12` → Network → cualquier petición a 22best4play.com
5. Headers → Request Headers → **Cookie** → copia todo el valor
6. Pega aquí (reemplaza el contenido anterior)

Las cookies **caducan cada ~6-12h**. Si ves errores de autenticación, regenera.

## *.session / *.session.json
Archivos de sesión de Telethon (generados automáticamente en el primer login).
No los commitees, pero tampoco los borres — evitan re-autenticar cada vez.
