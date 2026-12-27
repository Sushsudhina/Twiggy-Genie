# Twiggy Genie 🍽️

**Order food from any AI assistant, over MCP.**

Twiggy Genie is a conversational food-ordering application that helps users discover restaurants, explore menus, manage carts, and place and track orders.

## Features
- Search restaurants and explore food menus.
- Filter dishes and view food details.
- Create carts and add or remove items.
- Preview orders before placing them.
- Place, track, and cancel orders.
- MCP server integration for AI assistant interactions.

## Technology Stack
- **Backend:** Python, FastAPI, SQLAlchemy
- **Frontend:** React, Vite, JavaScript
- **Database:** SQLite
- **AI Integration:** Model Context Protocol (MCP)

## Project Structure
- `app/` – Backend application and MCP server.
- `frontend/` – React web application.
- `data/twiggy_genie_v1/` – Restaurant and dish datasets.

## Running Locally

### Backend
```bash
python -m uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Project
Developed as part of India AI Open – Round 2 Build Challenge.
