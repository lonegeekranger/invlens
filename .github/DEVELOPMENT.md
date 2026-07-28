# Development Guide

## Project Overview

**invlens** es una aplicación local que genera reportes de riesgo de portafolio de inversión. Stack: Python (backend) + HTML/CSS/JS (frontend).

### Key Concepts

- **Portfolio YAML**: `data/portfolio.yaml` es la única fuente de verdad para tenencias.
- **Market Data YAML**: `data/market-data.yaml` se genera automáticamente via Claude API.
- **Server**: `python3 scripts/serve.py` levanta un servidor local en `http://localhost:8000`.
- **Frontend**: Renderizado 100% client-side desde YAML (sin frameworks, solo js-yaml + CSS).

---

## Setup Local

### Prerequisites
- Python 3.9+
- `pip` and `venv`
- API key de Anthropic (para llamadas a Claude)

### Installation

```bash
# 1. Clone and navigate
git clone <repo>
cd invlens

# 2. Create virtual environment
python3 -m venv .venv
source .venv/bin/activate  # macOS/Linux
# .\.venv\Scripts\activate  # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure API key
cp config/config.example.yaml config/config.yaml
# Edit config/config.yaml: add your anthropic_api_key

# 5. Run server
python3 scripts/serve.py
# Open http://localhost:8000 in browser
```

### Environment Variables (Optional)

```bash
export ANTHROPIC_API_KEY="sk-..."
# or set in config/config.yaml
```

---

## Development Workflow

### Adding/Modifying Holdings

Edit `data/portfolio.yaml`:

```yaml
- country: US        # US, CL, or null for crypto
  symbol: VOO        # Ticker symbol
  shares: 6.6915     # Number of shares/units
  asset_class: equity_etf  # Classification
```

Then click "Actualizar análisis" in the UI to regenerate the report.

### Adjusting Analysis Prompt

Edit `config/analysis_prompt.md`. Placeholders:
- `{{HOLDINGS}}` → JSON of portfolio
- `{{DATE}}` → Current date
- `{{HORIZON}}` → 12 months (or from config)
- `{{LANGUAGE}}` → "es" (Spanish, or from config)

### Modifying Frontend

Edit `html/index.html`:
- Fetch `/api/data` → parse YAML client-side
- Compute metrics (beta, risk index, projections)
- Render sections: metrics, distribution, catalysts, black swans, verdict

**Rules:**
- Never hardcode holdings or amounts
- Use semantic HTML + CSS (no frameworks)
- Responsive: max-width 430px mobile, scales to desktop
- Dark theme by default (`#08090d`), light theme toggle in localStorage

### Modifying Backend

Edit `scripts/serve.py`:
- `GET /api/data` → return portfolio + market-data YAML
- `POST /api/update` → read portfolio → Claude API → validate → save market-data.yaml

**Rules:**
- API key only server-side (never sent to client)
- Validate generated YAML has exactly the symbols from portfolio
- Error handling: if generation fails, preserve existing market-data.yaml

---

## Using AI Assistants

### With Claude Code (VS Code + Copilot Chat)

Claude Code reads `CLAUDE.md` for detailed instructions:
- Structure of HTML report (sections, order)
- Financial calculations (beta, risk index, robustness score)
- Design system (colors, fonts, responsive layout)

**Best for:** Generating or heavily modifying HTML/frontend.

### With GitHub Copilot (VS Code + Copilot Chat)

GitHub Copilot reads `.copilot-instructions.md` for context:
- Project architecture and file structure
- Data flow (YAML → frontend/backend)
- Code rules and validation logic
- Development workflow

**Best for:** Coding suggestions, refactoring, debugging, backend logic.

### Shared Configuration

Both assistants benefit from:
- **`.vscode/settings.json`**: Shared editor config (formatter, linting)
- **`.vscode/extensions.json`**: Recommended extensions
- **`.vscode/launch.json`**: Python debugging configs

---

## Testing

### Manual Testing

1. Start server: `python3 scripts/serve.py`
2. Open http://localhost:8000
3. Verify portfolio loads from `data/portfolio.yaml`
4. Click "Actualizar análisis" to test backend
5. Toggle theme (light/dark) to verify localStorage persistence

### Validation Checklist

When adding features:
- [ ] Holdings in YAML parse correctly
- [ ] Calculations match expected values
- [ ] HTML renders without console errors
- [ ] Responsive design works on mobile/desktop
- [ ] Theme toggle persists across page reloads
- [ ] "Actualizar análisis" regenerates without errors
- [ ] Generated YAML matches portfolio symbols exactly

---

## File Structure Reference

```
invlens/
├── .vscode/
│   ├── settings.json         # Shared editor config
│   ├── extensions.json       # Recommended extensions
│   └── launch.json           # Python debug configs
├── .github/
│   └── DEVELOPMENT.md        # This file
├── .copilot-instructions.md  # GitHub Copilot context
├── CLAUDE.md                 # Claude Code context
├── README.md                 # User-facing documentation
├── requirements.txt          # Python dependencies
├── config/
│   ├── config.example.yaml   # Config template
│   ├── config.yaml           # [GITIGNORED] Your actual config
│   └── analysis_prompt.md    # LLM prompt (editable)
├── data/
│   ├── portfolio.yaml        # Holdings (SINGLE SOURCE OF TRUTH)
│   └── market-data.yaml      # Generated analysis
├── html/
│   └── index.html            # Frontend (client-side rendering)
└── scripts/
    └── serve.py              # Backend (Flask/similar)
```

---

## Common Issues

### "API key not found"
- Copy `config/config.example.yaml` to `config/config.yaml`
- Add your `anthropic_api_key` to `config/config.yaml`
- Restart server

### "Market data not updating"
- Check server logs for Claude API errors
- Verify internet connection
- Ensure portfolio.yaml is valid YAML

### "Portfolio not loading in UI"
- Check browser console for JS errors
- Verify `/api/data` returns valid YAML
- Check `data/portfolio.yaml` syntax

### "Theme toggle not working"
- Check browser console for JS errors
- Verify localStorage is enabled
- Clear browser cache and reload

---

## Contributing

1. Make changes in a feature branch
2. Test locally (see Testing section)
3. Update docs if changing architecture/API
4. Ensure `.gitignore` rules are followed (no secrets in commits)
5. Write clear commit messages

---

## Security Notes

- ⚠️ **Never commit `config/config.yaml`** (contains API key)
- ⚠️ **Never expose API key in frontend code**
- ✅ API key is server-side only
- ✅ Frontend is pure HTML/CSS/JS (no authentication needed)

---

## Resources

- **CLAUDE.md**: Detailed instructions for Claude Code (HTML/design/calculations)
- **.copilot-instructions.md**: Instructions for GitHub Copilot (architecture/code rules)
- **README.md**: User setup and usage
- **Anthropic Docs**: https://docs.anthropic.com (SDK, models, tools)

---

**Questions?** Check the relevant instruction file (CLAUDE.md, .copilot-instructions.md, or README.md) or inspect the code—it's written to be self-documenting.
