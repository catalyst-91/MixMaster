"""Run the local MixMaster station with a desktop tray menu."""
import threading
import webbrowser


def run_tray(server, url):
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError as error:
        raise SystemExit('Install the optional tray dependencies: pip install pystray Pillow') from error

    image = Image.new('RGB', (64, 64), '#171c2a')
    drawing = ImageDraw.Draw(image)
    drawing.line([(12, 48), (12, 16), (25, 33), (38, 16), (38, 48)],
                 fill='#21d9ed', width=5)
    drawing.line([(45, 16), (45, 48), (54, 48)], fill='#bc79ff', width=5)

    def open_decks(icon, item):
        webbrowser.open(url)

    def quit_mixmaster(icon, item):
        server.should_exit = True
        icon.stop()

    icon = pystray.Icon('mixmaster', image, 'MixMaster', pystray.Menu(
        pystray.MenuItem('Open MixMaster', open_decks, default=True),
        pystray.MenuItem('Quit MixMaster', quit_mixmaster),
    ))
    def serve():
        try:
            server.run()
        finally:
            icon.stop()

    worker = threading.Thread(target=serve, daemon=True)

    def setup(tray_icon):
        tray_icon.visible = True
        worker.start()

    icon.run(setup)
    server.should_exit = True
    if worker.ident is not None:
        worker.join(timeout=10)
