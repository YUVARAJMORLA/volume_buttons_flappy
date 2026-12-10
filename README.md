# Flappy Earphone

A Flappy Bird-style game with wired earphone controls (`Volume Up`, `Volume Down`, and `Middle Button`), available as:
1. **Desktop Pygame App** (`main.py`) — full Windows wired-earphone interception via `WH_KEYBOARD_LL` so volume buttons control the game without changing OS volume.
2. **Containerized Web App** (`Dockerfile` + `server.py` + `public/index.html`) — ready for **Render** (Docker) and **Vercel** (static web).

## Desktop Controls (Pygame)
- **Wired Earphone**:
  - `Volume Up`: Flap Up
  - `Volume Down`: Dive Down
  - `Middle Button` (Play/Pause): Pause / Resume (also Start / Retry)
- **Keyboard**:
  - `Space` / `Up` / `W`: Flap Up
  - `Down` / `S`: Dive Down
  - `P` / `Esc`: Pause / Resume
  - `R` / `Enter`: Retry on Game Over
  - `F1`: Toggle OS Volume Lock
  - `M`: Mute / Unmute SFX

### Run Locally (Desktop Pygame)
```bash
pip install -r requirements-desktop.txt
python main.py
```

## Deploy to Render (Docker Container)
`Dockerfile` and `render.yaml` are included.
1. Push this repository to GitHub.
2. On Render, choose **New + -> Web Service** (or **Blueprint** using `render.yaml`).
3. Connect your GitHub repo — Render will build the `Dockerfile` and serve on `$PORT` with `/health` check.

### Test Container Locally
```bash
docker build -t flappy-earphone .
docker run -p 10000:10000 flappy-earphone
```
Then open `http://localhost:10000`.

## Deploy to Vercel
`vercel.json` is configured to serve `public/index.html`.
1. Push this repository to GitHub.
2. Import the repository in Vercel and deploy (no extra build command needed).

> **Note on browser controls**: Browsers restrict direct interception of OS `Volume Up` / `Volume Down` hardware keys in some environments; on-screen buttons, keyboard controls, and `MediaSession` / `MediaPlayPause` are supported in the web edition, while `main.py` provides full hardware wired-earphone control on Windows.
