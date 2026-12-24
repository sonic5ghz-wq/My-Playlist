(() => {
  "use strict";

  const DEFAULT_PLAYLIST =
    "https://raw.githubusercontent.com/sonic5ghz-wq/My-Playlist/main/iptv.m3u";

  function parsePlaylist(text) {
    const lines = text.replace(/\r\n?/g, "\n").split("\n");
    const channels = [];
    let current = null;

    for (const line of lines) {
      const value = line.trim();
      if (!value) continue;

      if (value.startsWith("#EXTINF")) {
        const name = value.includes(",")
          ? value.slice(value.lastIndexOf(",") + 1).trim()
          : "Unnamed channel";
        const logoMatch = value.match(/tvg-logo="([^"]*)"/i);
        const idMatch = value.match(/tvg-id="([^"]*)"/i);
        current = {
          name: name || "Unnamed channel",
          logo: logoMatch ? logoMatch[1] : "",
          id: idMatch ? idMatch[1] : "",
          url: ""
        };
      } else if (!value.startsWith("#") && current) {
        current.url = value;
        channels.push(current);
        current = null;
      }
    }

    return channels.filter((channel) => /^https?:\/\//i.test(channel.url));
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const existing = document.querySelector(`script[src="${src}"]`);
      if (existing) {
        if (existing.dataset.loaded === "true") {
          resolve();
        } else {
          existing.addEventListener("load", resolve, { once: true });
          existing.addEventListener("error", reject, { once: true });
        }
        return;
      }

      const script = document.createElement("script");
      script.src = src;
      script.dataset.loaded = "false";
      script.onload = () => {
        script.dataset.loaded = "true";
        resolve();
      };
      script.onerror = reject;
      document.head.appendChild(script);
    });
  }

  function createPlayer(options = {}) {
    const playlistUrl = options.playlistUrl || DEFAULT_PLAYLIST;
    const mount = typeof options.mount === "string"
      ? document.querySelector(options.mount)
      : options.mount;

    if (!mount) {
      throw new Error("IScreen: mount element was not found");
    }

    const host = document.createElement("div");
    host.style.all = "initial";
    mount.replaceChildren(host);

    const shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <style>
        :host { display: block; font-family: system-ui, -apple-system, sans-serif; color: #eef2ff; }
        .player { display: grid; grid-template-columns: minmax(0, 2fr) minmax(260px, 1fr); gap: 16px; min-height: 520px; background: #080b14; }
        .stage { min-width: 0; background: #000; }
        video { display: block; width: 100%; aspect-ratio: 16 / 9; background: #000; }
        .sidebar { min-width: 0; border-left: 1px solid #20283a; background: #0d1120; }
        .search { position: sticky; top: 0; z-index: 1; padding: 12px; background: #0d1120; }
        input { box-sizing: border-box; width: 100%; height: 42px; border: 1px solid #303850; border-radius: 8px; padding: 0 12px; background: #151a2b; color: inherit; font: inherit; outline: none; }
        input:focus { border-color: #6d8cff; box-shadow: 0 0 0 3px rgba(109, 140, 255, .15); }
        .channels { max-height: 470px; overflow-y: auto; }
        button { display: grid; grid-template-columns: 48px minmax(0, 1fr); align-items: center; gap: 10px; width: 100%; min-height: 58px; border: 0; border-bottom: 1px solid #1c2233; padding: 7px 10px; background: transparent; color: inherit; text-align: left; cursor: pointer; }
        button:hover, button.active { background: #19213a; }
        img { width: 48px; height: 48px; object-fit: contain; border-radius: 6px; background: #151a2b; }
        .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .status { margin: 0; padding: 16px; color: #9da7c3; }
        @media (max-width: 720px) {
          .player { grid-template-columns: 1fr; min-height: 0; }
          .sidebar { border-left: 0; border-top: 1px solid #20283a; }
          .channels { max-height: 360px; }
        }
      </style>
      <div class="player">
        <div class="stage"><video controls playsinline autoplay></video></div>
        <aside class="sidebar">
          <div class="search"><input type="search" placeholder="Search channels" aria-label="Search channels"></div>
          <div class="channels"><p class="status">Loading channels...</p></div>
        </aside>
      </div>
    `;

    const video = shadow.querySelector("video");
    const search = shadow.querySelector("input");
    const channelList = shadow.querySelector(".channels");
    let channels = [];
    let hls = null;
    let activeButton = null;

    function stopPlayer() {
      if (hls) {
        hls.destroy();
        hls = null;
      }
      video.removeAttribute("src");
      video.load();
    }

    async function play(channel, button) {
      if (!channel || !channel.url) return;

      if (activeButton) activeButton.classList.remove("active");
      activeButton = button || null;
      if (activeButton) activeButton.classList.add("active");

      if (hls) {
        hls.destroy();
        hls = null;
      }

      const isHls = /\.m3u8(?:$|[?#])/i.test(channel.url);
      if (isHls && window.Hls && window.Hls.isSupported()) {
        hls = new window.Hls({ enableWorker: true });
        hls.loadSource(channel.url);
        hls.attachMedia(video);
      } else {
        video.src = channel.url;
        video.load();
      }

      try {
        await video.play();
      } catch (_) {
        // Autoplay may be blocked; controls remain available.
      }
    }

    function render(filter = "") {
      const query = filter.trim().toLowerCase();
      const visible = channels.filter((channel) =>
        channel.name.toLowerCase().includes(query)
      );

      channelList.replaceChildren();
      if (!visible.length) {
        const empty = document.createElement("p");
        empty.className = "status";
        empty.textContent = "No channels found.";
        channelList.appendChild(empty);
        return;
      }

      const fragment = document.createDocumentFragment();
      visible.forEach((channel) => {
        const button = document.createElement("button");
        button.type = "button";
        button.title = channel.name;

        const image = document.createElement("img");
        image.alt = "";
        image.loading = "lazy";
        if (channel.logo) image.src = channel.logo;

        const name = document.createElement("span");
        name.className = "name";
        name.textContent = channel.name;
        button.append(image, name);
        button.addEventListener("click", () => play(channel, button));
        fragment.appendChild(button);
      });
      channelList.appendChild(fragment);
    }

    search.addEventListener("input", () => render(search.value));

    const hlsUrl =
      "https://cdnjs.cloudflare.com/ajax/libs/hls.js/1.6.15/hls.min.js";

    loadScript(hlsUrl).catch(() => {
      // Native HLS playback remains available in browsers that support it.
    });

    fetch(playlistUrl, { headers: { Accept: "application/vnd.apple.mpegurl,text/plain,*/*" } })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.text();
      })
      .then((text) => {
        channels = parsePlaylist(text);
        render();
        if (channels.length) play(channels[0], channelList.querySelector("button"));
      })
      .catch((error) => {
        channelList.innerHTML = "";
        const status = document.createElement("p");
        status.className = "status";
        status.textContent = `Unable to load playlist: ${error.message}`;
        channelList.appendChild(status);
      });

    return {
      play,
      stop: stopPlayer,
      getChannels: () => channels.slice()
    };
  }

  const api = Object.freeze({
    parsePlaylist,
    createPlayer
  });

  window.IScreenPlatform = api;
  window.dispatchEvent(new CustomEvent("iscreen-platform-ready", { detail: api }));
})();
