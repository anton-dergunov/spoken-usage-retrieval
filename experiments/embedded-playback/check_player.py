"""Ask YouTube's real embedded player whether videos play on a page with a given address.

Each video is loaded, muted, through the IFrame API in headless Chrome, until it plays or fails.
The result is `playing`, `timeout` or `error <code>`; 101 and 150 mean that YouTube refuses to embed.
Any host name or IP address can be tested, because Chrome is told to send it to this computer.

    uv run --no-project --with playwright python experiments/embedded-playback/check_player.py \
        videos.txt --address localhost 127.0.0.1 nas.local --output results.jsonl

`videos.txt` has one video ID per line. A run stops after `--seconds`; split a long list over
several runs. It needs Google Chrome.
"""

from __future__ import annotations

import argparse
import asyncio
import http.server
import json
import threading
import time
from pathlib import Path

from playwright.async_api import async_playwright

PAGE = b"""<!doctype html><script src="https://www.youtube.com/iframe_api"></script><script>
const ready = new Promise((resolve) => { window.onYouTubeIframeAPIReady = resolve; });
window.check = async (videoId) => {
  await ready;
  return new Promise((resolve) => {
    const mount = document.body.appendChild(document.createElement("div"));
    let player;
    const finish = (result) => {
      clearTimeout(timer);
      try { player.destroy(); } catch { /* it never loaded */ }
      resolve(result);
    };
    const timer = setTimeout(() => finish("timeout"), 15000);
    player = new YT.Player(mount, {
      width: 480, height: 270, videoId,
      playerVars: { autoplay: 1, mute: 1, origin: location.origin },
      events: {
        onError: ({ data }) => finish(`error ${data}`),
        onStateChange: ({ data }) => { if (data === YT.PlayerState.PLAYING) finish("playing"); },
      },
    });
  });
};
</script><body></body>"""


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *_: object) -> None:
        pass


async def check(videos: list[str], addresses: list[str], output: Path, seconds: int) -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    waiting = [(address, video) for video in videos for address in addresses][::-1]
    end = time.monotonic() + seconds
    rules = ", ".join(f"MAP {address} 127.0.0.1" for address in addresses if address != "127.0.0.1")
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            channel="chrome",
            args=[
                "--autoplay-policy=no-user-gesture-required",
                "--mute-audio",
                f"--host-resolver-rules={rules}",
            ],
        )
        with output.open("a", encoding="utf-8") as results:

            async def work() -> None:
                tab = await browser.new_page()
                current = None
                while waiting and time.monotonic() < end:
                    address, video = waiting.pop()
                    if address != current:
                        await tab.goto(f"http://{address}:{server.server_port}/")
                        current = address
                    result = await tab.evaluate("(id) => check(id)", video)
                    row = {"video_id": video, "address": address, "result": result}
                    results.write(json.dumps(row) + "\n")
                    results.flush()
                    print(video, address, result, flush=True)
                    await asyncio.sleep(0.3)

            await asyncio.gather(*(work() for _ in range(4)))
        await browser.close()
    server.shutdown()
    return len(waiting)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("videos", type=Path)
    parser.add_argument("--address", nargs="+", default=["localhost"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=55)
    args = parser.parse_args()
    videos = [line.split()[0] for line in args.videos.read_text().splitlines() if line.strip()]
    left = asyncio.run(check(videos, args.address, args.output, args.seconds))
    print(f"{left} checks left")


if __name__ == "__main__":
    main()
