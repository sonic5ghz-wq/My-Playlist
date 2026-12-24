(() => {
  "use strict";

  const STREAM_URL =
    "https://w03eiag4q5yh.rockstreamer.com/rockstv/EXP-ENTERTAINMENT/playlist.m3u8";
  const video = document.querySelector("#video");
  const status = document.querySelector("#status");

  function setStatus(message, isError = false) {
    status.textContent = message;
    status.dataset.error = String(isError);
  }

  function attachHls() {
    if (window.Hls && window.Hls.isSupported()) {
      const hls = new window.Hls();
      hls.on(window.Hls.Events.MEDIA_ATTACHED, () => {
        hls.loadSource(STREAM_URL);
      });
      hls.on(window.Hls.Events.MANIFEST_PARSED, () => {
        setStatus("Stream loaded. Press Play in the video controls.");
      });
      hls.on(window.Hls.Events.ERROR, (_event, data) => {
        if (!data.fatal) return;
        const detail = data.type === window.Hls.ErrorTypes.NETWORK_ERROR
          ? "The stream could not be reached."
          : "The stream could not be played.";
        setStatus(`${detail} Check that the stream is online and allows browser playback (CORS).`, true);
        hls.destroy();
      });
      hls.attachMedia(video);
      return;
    }

    if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = STREAM_URL;
      video.addEventListener("loadedmetadata", () => {
        setStatus("Stream loaded. Press Play in the video controls.");
      }, { once: true });
      video.addEventListener("error", () => {
        setStatus("The stream could not be played. Check that it is online and allows browser playback.", true);
      }, { once: true });
      return;
    }

    setStatus("This browser does not support HLS playback.", true);
  }

  if (window.Hls) {
    attachHls();
  } else {
    setStatus("HLS.js could not be loaded. Check your internet connection.", true);
  }
})();
