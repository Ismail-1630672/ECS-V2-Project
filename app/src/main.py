from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse, HTMLResponse
import os, hashlib, time, json
from .db import put_mapping, get_mapping, get_backend_type, increment_clicks
from .events import publish_click_event

app = FastAPI()


@app.get("/", response_class=HTMLResponse)
def homepage():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>URL Shortener</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {
                background: linear-gradient(135deg, #052e16, #16a34a);
                font-family: Arial, sans-serif;
                color: white;
                display: flex;
                justify-content: center;
                align-items: center;
                min-height: 100vh;
                margin: 0;
            }

            .container {
                background: white;
                color: #1e3a8a;
                padding: 40px;
                border-radius: 15px;
                width: 400px;
                max-width: 80%;
                text-align: center;
                box-shadow: 0 10px 30px #0003;
            }

            input, button {
                width: 100%;
                padding: 12px;
                margin-top: 15px;
                border-radius: 8px;
                box-sizing: border-box;
                font-size: 16px;
            }

            input {
                border: 1px solid #ccc;
            }

            button {
                background: #2563eb;
                color: white;
                border: none;
                cursor: pointer;
            }

            button:hover {
                background: #1e40af;
            }

            #result {
                margin-top: 20px;
                overflow-wrap: anywhere;
            }

            a {
                color: #2563eb;
            }

            footer {
                margin-top: 30px;
                font-size: 12px;
                color: #64748b;
            }
        </style>
    </head>

    <body>
        <div class="container">
            <h1>🔗 URL Shortener</h1>
            <p>Shorten your links in seconds.</p>

            <input type="url" id="url"
                   placeholder="Enter your long URL">

            <button onclick="shortenURL()">Shorten URL</button>

            <div id="result"></div>

            <footer>
                Powered by AWS ECS Fargate & FastAPI
            </footer>
        </div>

        <script>
            async function shortenURL() {
                const url = document.getElementById("url").value.trim();
                const result = document.getElementById("result");

                if (!url.startsWith("https://") &&
                    !url.startsWith("http://")) {
                    result.textContent = "Please enter a valid URL.";
                    return;
                }

                try {
                    const response = await fetch("/shorten", {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json"
                        },
                        body: JSON.stringify({url: url})
                    });

                    const data = await response.json();

                    if (!response.ok) {
                        result.textContent = "Failed to shorten URL.";
                        return;
                    }

                    const link = document.createElement("a");
                    link.href = new URL(
                        data.short_url, window.location.origin + "/"
                    ).href;
                    link.textContent = link.href;
                    link.target = "_blank";
                    link.rel = "noopener noreferrer";

                    result.textContent = "Your shortened URL: ";
                    result.appendChild(link);

                } catch (error) {
                    result.textContent = "Something went wrong.";
                }
            }
        </script>
    </body>
    </html>
    """



@app.get("/healthz")
def health():
    return {"status": "ok", "ts": int(time.time()), "db": get_backend_type()}


@app.post("/shorten")
async def shorten(req: Request):
    body = await req.json()
    url = body.get("url")
    if not url:
        raise HTTPException(400, "url required")
    short = hashlib.sha256(url.encode()).hexdigest()[:8]
    put_mapping(short, url)
    base_url = os.environ.get("BASE_URL", "")
    return {"short": short, "url": url, "short_url": f"{base_url}/{short}" if base_url else short}


@app.get("/stats/{short_id}")
def stats(short_id: str):
    item = get_mapping(short_id)
    if not item:
        raise HTTPException(404, "not found")
    return {"short": short_id, "url": item["url"], "clicks": item.get("clicks", 0)}


@app.get("/{short_id}")
def resolve(short_id: str, request: Request):
    item = get_mapping(short_id)
    if not item:
        raise HTTPException(404, "not found")

    # Increment click count
    increment_clicks(short_id)

    # Publish click event to SQS for analytics processing
    publish_click_event(
        short_code=short_id,
        ip=request.client.host if request.client else "unknown",
        user_agent=request.headers.get("user-agent", ""),
        referer=request.headers.get("referer", ""),
    )

    return RedirectResponse(item["url"])
