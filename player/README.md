# HLS player

Run `python3 serve_player.py` from the repository root, then open
<http://127.0.0.1:8000/>. The page uses native HLS where available and HLS.js
otherwise. Press Play in the video controls after the stream loads.

The Python server only hosts these static player files; it does not relay or
modify the stream. Playback depends on the remote playlist being online and
permitting browser access (including CORS for HLS.js). A local player cannot
override restrictions enforced by the stream provider.
