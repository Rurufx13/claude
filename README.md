# 22bet Auto-Bet v3

Bot que escucha dos canales de Telegram con señales de apuestas y las ejecuta
automáticamente en tu cuenta de 22bet.

## Canales soportados

| Canal | Tipo | ID |
|-------|------|----|
| 22 Bet LIVES V2 | Live | `-1003323450701` |
| 1XBET EV 2.0 | Pre-match | `-1003826795511` |

> **Truco**: el canal pre-match manda URLs de 1xbet.es, pero 22bet y 1xbet
> comparten infraestructura (mismo game_id, mismos mercados). El bot sustituye
> el dominio automáticamente.

## Requisitos

- Python 3.11+
- Cuenta de 22bet con sesión válida
- Datos móviles en España (22bet bloqueado en redes domésticas)
- API ID + Hash de Telegram → [my.telegram.org](https://my.telegram.org)

## Instalación

```powershell
python -m pip install -r requirements.txt
```

## Configuración

```powershell
copy .env.example .env
# Edita .env con tus credenciales
```

Luego mete las cookies de 22bet en `session/cookies.txt`
(ver `session/README.md` para instrucciones).

## Uso

```powershell
# Verificar que todo está configurado
python main.py --healthcheck

# Modo simulación (no apuesta dinero) — EMPEZAR SIEMPRE AQUÍ
python main.py --dry-run

# Probar parseo de una señal concreta
python main.py --test-bet "https://22best4play.com/es/live/football/51234567-..." 2.07

# Bot en modo real (solo cuando DRY_RUN=false en .env)
python main.py

# Listar grupos de Telegram (para encontrar IDs)
python list_chats.py
python list_chats.py --filter 22bet
```

## Estructura

```
config/
  settings.py              configuración desde .env
core/
  session_loader.py        carga cookies + deriva x-hd
  api_client.py            cliente HTTP live (curl_cffi)
  api_client_prematch.py   cliente HTTP pre-match
  market_resolver.py       mapea mercado → event_id en la API
  message_parser.py        parser canal live
  message_parser_1xbet.py  parser canal pre-match + sustitución dominio
  bet_executor.py          flujo completo: resolver → validar → apostar
  telegram_listener.py     listener dual + cola secuencial
session/
  cookies.txt              cookies de 22bet (NO commitear)
logs/
  bot.log                  log completo con rotación
```

## Anti-bot

El ratio de éxito actual en live es ~30% (shadowban silencioso).
Primera optimización en v3: **cola secuencial con delay 5-12s** entre apuestas
reales. Los signos de shadowban se loguean con `betGUID`.

## Reglas de seguridad

- `DRY_RUN=true` por defecto — cambiar solo tras validación
- `MAX_STAKE=2.00` — no subir hasta confirmar ratio de éxito
- **Nunca** commitear `.env` ni `session/cookies.txt`
- **Nunca** pegar cookies en ningún chat
