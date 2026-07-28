#!/usr/bin/env python3
"""Servidor local del reporte de riesgo de portafolio.

Sirve html/index.html + estáticos y expone un backend mínimo:

  GET  /               -> html/index.html
  GET  /styles.css     -> html/styles.css
  GET  /api/data       -> { portfolio: <yaml>, market: <yaml>, generated_at }
  POST /api/update     -> lee portfolio.yaml, llama a Claude (web_search) para
                          buscar precios + regenerar el análisis, valida y
                          escribe data/market-data.yaml. Devuelve la data fresca.

La API key vive solo en config/config.yaml (gitignored) y se usa únicamente
server-side; nunca se serializa al navegador.

Uso local:
    pip install -r requirements.txt
    python3 scripts/serve.py
    # abrir http://localhost:8000

Uso Cloud Run:
    - Crea Dockerfile + deploy con gcloud run deploy
    - PORT env var es seteada automáticamente
    - Escucha en 0.0.0.0:PORT
"""
from __future__ import annotations

import hmac
import json
import os
import socket
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
HTML_DIR = ROOT / "html"
CONFIG_DIR = ROOT / "config"

PORTFOLIO_LOCAL_YAML = DATA_DIR / "portfolio.local.yaml"
PORTFOLIO_DEFAULT_YAML = DATA_DIR / "portfolio.yaml"


def portfolio_path() -> Path:
    """Archivo de tenencias activo: el local (gitignored, datos reales) si
    existe; si no, el de ejemplo trackeado en git. Al guardar desde el editor
    se escribe sobre el archivo activo."""
    return PORTFOLIO_LOCAL_YAML if PORTFOLIO_LOCAL_YAML.exists() else PORTFOLIO_DEFAULT_YAML
MARKET_YAML = DATA_DIR / "market-data.yaml"
CONFIG_YAML = CONFIG_DIR / "config.yaml"
PROMPT_TEMPLATE = CONFIG_DIR / "analysis_prompt.md"

BEGIN_MARKER = "---BEGIN-MARKET-DATA---"
END_MARKER = "---END-MARKET-DATA---"

# Si está seteado, market-data.yaml se lee/escribe en este bucket de GCS en
# vez del filesystem local. Necesario en Cloud Run: el filesystem del
# contenedor es efímero y no se comparte entre instancias, así que sin esto
# un "Actualizar análisis" se pierde en el próximo cold start o no se ve
# reflejado en otra instancia que atienda un GET /api/data.
MARKET_DATA_BUCKET = os.getenv("MARKET_DATA_BUCKET", "").strip()
MARKET_DATA_BLOB = os.getenv("MARKET_DATA_BLOB", "market-data.yaml").strip()

# Challenge anti-abuso para POST /api/update. Si está seteado (env var en Cloud
# Run vía Secret Manager, o `update_challenge` en config.yaml local), el cliente
# debe enviarlo en el header X-Update-Challenge o el update se rechaza (401).
UPDATE_CHALLENGE_HEADER = "X-Update-Challenge"

REQUIRED_ASSET_FIELDS = [
    "name", "price", "currency", "sector", "beta", "volatility_tag",
    "defensive", "core_index", "expectation",
    "pesimista_pct", "conservador_pct", "optimista_pct",
    "valuation_dot", "health_dot", "growth_dot",
]
REQUIRED_TOP_FIELDS = [
    "generated_at", "fx", "assets", "portfolio_projection",
    "catalysts", "risks", "black_swans", "recommendations", "verdict",
]

STATIC_FILES = {
    "/": (HTML_DIR / "index.html", "text/html; charset=utf-8"),
    "/index.html": (HTML_DIR / "index.html", "text/html; charset=utf-8"),
    "/styles.css": (HTML_DIR / "styles.css", "text/css; charset=utf-8"),
}


# --------------------------------------------------------------------------- #
# Config / datos
# --------------------------------------------------------------------------- #
def load_config() -> dict:
    cfg: dict = {}
    if CONFIG_YAML.exists():
        cfg = yaml.safe_load(CONFIG_YAML.read_text(encoding="utf-8")) or {}
    cfg.setdefault("model", "claude-opus-4-8")
    cfg.setdefault("effort", "high")
    cfg.setdefault("horizon_months", 12)
    cfg.setdefault("language", "es")
    cfg.setdefault("port", 8000)

    # La API key puede venir de env var (Cloud Run: --set-env-vars o Secret
    # Manager montado como env var) o de config/config.yaml (uso local).
    env_key = os.getenv("ANTHROPIC_API_KEY")
    if env_key:
        cfg["anthropic_api_key"] = env_key.strip()
    elif not cfg.get("anthropic_api_key") and not CONFIG_YAML.exists():
        raise FileNotFoundError(
            "Falta config/config.yaml o la env var ANTHROPIC_API_KEY. "
            "Copia config/config.example.yaml y completa tu API key, o setea ANTHROPIC_API_KEY."
        )
    return cfg


def get_update_challenge() -> str:
    """Challenge requerido para /api/update. env var UPDATE_CHALLENGE tiene
    prioridad (Cloud Run); si no, cae a `update_challenge` en config.yaml.
    Cadena vacía => sin challenge (uso local sin restricción)."""
    env = os.getenv("UPDATE_CHALLENGE")
    if env and env.strip():
        return env.strip()
    if CONFIG_YAML.exists():
        cfg = yaml.safe_load(CONFIG_YAML.read_text(encoding="utf-8")) or {}
        val = cfg.get("update_challenge")
        if val:
            return str(val).strip()
    return ""


def read_portfolio() -> dict:
    return yaml.safe_load(portfolio_path().read_text(encoding="utf-8")) or {}


def validate_portfolio(raw_yaml: str) -> dict:
    """Valida el YAML de tenencias que llega del editor. Lanza ValueError con
    mensaje claro si está mal; el archivo en disco NO se toca en ese caso."""
    try:
        parsed = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise ValueError(f"YAML inválido: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("El YAML debe ser un mapa con una lista 'assets'.")
    assets = parsed.get("assets")
    if not isinstance(assets, list) or not assets:
        raise ValueError("Falta la lista 'assets' o está vacía.")
    seen = set()
    for i, a in enumerate(assets, start=1):
        if not isinstance(a, dict):
            raise ValueError(f"Activo #{i}: debe ser un mapa (symbol, shares, ...).")
        symbol = a.get("symbol")
        if not symbol or not isinstance(symbol, str):
            raise ValueError(f"Activo #{i}: falta 'symbol' (texto).")
        if symbol in seen:
            raise ValueError(f"Símbolo duplicado: {symbol}.")
        seen.add(symbol)
        shares = a.get("shares")
        if not isinstance(shares, (int, float)) or isinstance(shares, bool) or shares <= 0:
            raise ValueError(f"{symbol}: 'shares' debe ser un número > 0.")
        if not a.get("asset_class") or not isinstance(a.get("asset_class"), str):
            raise ValueError(f"{symbol}: falta 'asset_class' (texto).")
        if "country" not in a:
            raise ValueError(f"{symbol}: falta 'country' (código de país o null).")
    return parsed


def portfolio_symbols(portfolio: dict) -> list[str]:
    return [a["symbol"] for a in portfolio.get("assets", []) if a.get("symbol")]


def holdings_text(portfolio: dict) -> str:
    lines = []
    for a in portfolio.get("assets", []):
        country = a.get("country") or "—"
        lines.append(
            f"- {a.get('symbol')}: {a.get('shares')} unidades | "
            f"país: {country} | clase: {a.get('asset_class')}"
        )
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Persistencia de market-data.yaml (local o GCS)
# --------------------------------------------------------------------------- #
def _gcs_bucket():
    from google.cloud import storage  # import perezoso: uso local no lo necesita

    return storage.Client().bucket(MARKET_DATA_BUCKET)


def read_market_yaml() -> str:
    if MARKET_DATA_BUCKET:
        blob = _gcs_bucket().blob(MARKET_DATA_BLOB)
        if not blob.exists():
            return ""
        return blob.download_as_text(encoding="utf-8")
    if MARKET_YAML.exists():
        return MARKET_YAML.read_text(encoding="utf-8")
    return ""


def write_market_yaml(text: str) -> None:
    if MARKET_DATA_BUCKET:
        blob = _gcs_bucket().blob(MARKET_DATA_BLOB)
        blob.upload_from_string(text, content_type="text/yaml")
        return
    MARKET_YAML.write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- #
# Claude
# --------------------------------------------------------------------------- #
def render_prompt(cfg: dict, portfolio: dict) -> str:
    template = PROMPT_TEMPLATE.read_text(encoding="utf-8")
    today = datetime.now(timezone.utc).date().isoformat()
    return (
        template
        .replace("{{HOLDINGS}}", holdings_text(portfolio))
        .replace("{{DATE}}", today)
        .replace("{{HORIZON}}", str(cfg["horizon_months"]))
        .replace("{{LANGUAGE}}", cfg["language"])
    )


def call_claude(cfg: dict, system_prompt: str) -> str:
    """Llama a Claude con web_search y devuelve el texto final concatenado."""
    import anthropic  # import perezoso: /api/data no requiere el SDK

    api_key = (cfg.get("anthropic_api_key") or "").strip()
    if not api_key:
        raise ValueError(
            "anthropic_api_key vacía en config/config.yaml. Agrega tu API key."
        )

    client = anthropic.Anthropic(api_key=api_key)
    tools = [{"type": "web_search_20260209", "name": "web_search"}]
    messages = [{
        "role": "user",
        "content": "Investiga y genera ahora el market-data.yaml actualizado a hoy.",
    }]

    final = None
    for _ in range(6):  # tolera pause_turn del loop server-side de web_search
        with client.messages.stream(
            model=cfg["model"],
            max_tokens=16000,
            thinking={"type": "adaptive"},
            output_config={"effort": cfg["effort"]},
            tools=tools,
            system=system_prompt,
            messages=messages,
        ) as stream:
            final = stream.get_final_message()
        if final.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": final.content})
            continue
        break

    if final is None:
        raise RuntimeError("Sin respuesta del modelo.")
    if final.stop_reason == "refusal":
        raise RuntimeError("El modelo rechazó la solicitud (stop_reason=refusal).")

    text = "".join(b.text for b in final.content if getattr(b, "type", "") == "text")
    if not text.strip():
        raise RuntimeError("La respuesta del modelo no contiene texto.")
    return text


def extract_market_yaml(text: str) -> str:
    if BEGIN_MARKER in text and END_MARKER in text:
        chunk = text.split(BEGIN_MARKER, 1)[1].split(END_MARKER, 1)[0]
        return chunk.strip()
    # Fallback: bloque ```yaml ... ```
    if "```" in text:
        parts = text.split("```")
        for i in range(1, len(parts), 2):
            block = parts[i]
            first_nl = block.find("\n")
            body = block[first_nl + 1:] if first_nl != -1 else block
            if "assets" in body:
                return body.strip()
    raise ValueError(
        "No se encontraron los delimitadores del market-data.yaml en la respuesta del modelo."
    )


def validate_market(raw_yaml: str, symbols: list[str]) -> dict:
    parsed = yaml.safe_load(raw_yaml)
    if not isinstance(parsed, dict):
        raise ValueError("El YAML generado no es un mapa válido.")

    missing_top = [k for k in REQUIRED_TOP_FIELDS if k not in parsed]
    if missing_top:
        raise ValueError(f"Faltan bloques de nivel superior: {', '.join(missing_top)}")

    assets = parsed.get("assets")
    if not isinstance(assets, dict):
        raise ValueError("El bloque 'assets' debe ser un mapa por símbolo.")

    missing_assets = [s for s in symbols if s not in assets]
    if missing_assets:
        raise ValueError(
            f"Faltan datos para símbolos del portafolio: {', '.join(missing_assets)}"
        )

    for sym in symbols:
        info = assets[sym]
        if not isinstance(info, dict):
            raise ValueError(f"El activo {sym} no es un mapa.")
        missing_fields = [f for f in REQUIRED_ASSET_FIELDS if f not in info]
        if missing_fields:
            raise ValueError(
                f"Al activo {sym} le faltan campos: {', '.join(missing_fields)}"
            )

    if not isinstance(parsed.get("fx"), dict) or "clp_usd" not in parsed["fx"]:
        raise ValueError("Falta fx.clp_usd.")
    return parsed


def run_update(cfg: dict) -> dict:
    portfolio = read_portfolio()
    symbols = portfolio_symbols(portfolio)
    if not symbols:
        raise ValueError("data/portfolio.yaml no tiene símbolos.")

    system_prompt = render_prompt(cfg, portfolio)
    text = call_claude(cfg, system_prompt)
    raw_yaml = extract_market_yaml(text)
    validate_market(raw_yaml, symbols)  # lanza si algo está mal -> NO se sobrescribe

    write_market_yaml(raw_yaml + "\n")
    return build_data_payload()


def build_data_payload() -> dict:
    portfolio_text = portfolio_path().read_text(encoding="utf-8")
    market_text = read_market_yaml()
    generated_at = None
    if market_text:
        try:
            generated_at = (yaml.safe_load(market_text) or {}).get("generated_at")
        except yaml.YAMLError:
            generated_at = None
    return {
        "portfolio": portfolio_text,
        "market": market_text,
        "generated_at": generated_at,
        "challenge_required": bool(get_update_challenge()),
    }


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    server_version = "invlens/1.0"
    # HTTP/1.1: sin esto BaseHTTPRequestHandler responde en HTTP/1.0 y el proxy
    # de Cloud Run no cierra bien el framing de respuestas largas (/api/update
    # tarda 1-2 min), dejando el fetch del navegador colgado aunque el server
    # ya terminó. Requiere Content-Length en cada respuesta (lo tenemos).
    protocol_version = "HTTP/1.1"

    def handle(self) -> None:
        try:
            super().handle()
        except (ConnectionResetError, BrokenPipeError):
            # El cliente cerró la conexión keep-alive después de recibir la
            # respuesta (típico del navegador tras el fetch largo de
            # /api/update). La respuesta ya se entregó: es ruido, no un error.
            pass

    def _drain_body(self) -> None:
        """Consume el cuerpo del request (si lo hay) para no desincronizar la
        conexión keep-alive de HTTP/1.1."""
        length = int(self.headers.get("Content-Length") or 0)
        if length > 0:
            self.rfile.read(length)

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, socket.error):
            # El cliente cerró la conexión (tab cerrado/recargado) antes de
            # recibir la respuesta. El trabajo ya se hizo (p.ej. el YAML ya
            # se escribió); no hay nada más que hacer del lado del servidor.
            pass

    def _send_static(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self._send_json({"error": f"No encontrado: {path.name}"}, 404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        route = self.path.split("?", 1)[0]
        if route == "/api/data":
            try:
                self._send_json(build_data_payload())
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, 500)
            return
        if route in STATIC_FILES:
            self._send_static(*STATIC_FILES[route])
            return
        self._send_json({"error": "Ruta no encontrada"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        route = self.path.split("?", 1)[0]
        if route == "/api/portfolio":
            self._handle_portfolio_save()
            return
        self._drain_body()
        if route != "/api/update":
            self._send_json({"error": "Ruta no encontrada"}, 404)
            return
        challenge = get_update_challenge()
        if challenge:
            provided = (self.headers.get(UPDATE_CHALLENGE_HEADER) or "").strip()
            if not hmac.compare_digest(provided, challenge):
                self._send_json({"ok": False, "error": "Challenge incorrecto."}, 401)
                return
        try:
            cfg = load_config()
            data = run_update(cfg)
            self._send_json({"ok": True, "data": data})
        except (ValueError, FileNotFoundError) as exc:
            # errores esperables (config/validación): el YAML previo NO se tocó
            self._send_json({"ok": False, "error": str(exc)}, 422)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 500)

    def _handle_portfolio_save(self) -> None:
        """POST /api/portfolio: body JSON {"yaml": "..."}. Valida el YAML de
        tenencias y lo escribe sobre el archivo activo (local si existe).
        La regeneración del análisis la dispara el frontend vía /api/update
        (que sí exige challenge), así este endpoint queda barato y sin gate."""
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._send_json({"ok": False, "error": "Body JSON inválido."}, 400)
            return
        text = body.get("yaml")
        if not isinstance(text, str) or not text.strip():
            self._send_json({"ok": False, "error": "Falta el campo 'yaml'."}, 400)
            return
        try:
            validate_portfolio(text)
        except ValueError as exc:
            self._send_json({"ok": False, "error": str(exc)}, 422)
            return
        path = portfolio_path()
        path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        self._send_json({"ok": True, "data": build_data_payload(), "file": path.name})

    def log_message(self, fmt: str, *args) -> None:  # menos ruido
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main() -> int:
    try:
        cfg = load_config()
    except FileNotFoundError as exc:
        print(f"[warn] {exc}", file=sys.stderr)
        cfg = {"port": 8000}
    
    # Cloud Run sets PORT env var; otherwise use config
    port = int(os.getenv("PORT", cfg.get("port", 8000)))
    
    # Cloud Run needs 0.0.0.0; local dev uses 127.0.0.1
    host = os.getenv("HOST", "127.0.0.1") if "PORT" not in os.environ else "0.0.0.0"
    
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"invlens escuchando en http://{host}:{port}  (Ctrl+C para salir)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSaliendo…")
        server.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
