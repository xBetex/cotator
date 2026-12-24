import webbrowser

from .config import load
from .server import App, make_server

config = load()
server = make_server(App(config))
url = f"http://127.0.0.1:{config.port}/"
print(f"Cotator em {url} (Ctrl+C para sair)")
webbrowser.open(url)
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
