(function () {
  "use strict";
  var search = document.getElementById("youtube-search");
  var status = document.getElementById("youtube-status");
  var lives = document.getElementById("youtube-lives");
  var channels = document.getElementById("youtube-channels");
  var directory = [];
  var report = null;
  var pending = 2;
  var regions;
  try { regions = new Intl.DisplayNames(["pt-BR"], {type:"region"}); } catch (error) {}

  function read(path, callback) {
    var request = new XMLHttpRequest();
    request.open("GET", path, true);
    request.timeout = 12000;
    request.onloadend = function () {
      var data = null;
      try { if (request.status === 200) data = JSON.parse(request.responseText); } catch (error) {}
      callback(data);
      pending--;
      render();
    };
    request.send();
  }

  function videoUrl(id) {
    return "https://www.youtube.com/watch?v=" + id;
  }

  function country(code) {
    if (!regions || !/^[A-Z]{2}$/.test(code)) return code || "";
    return regions.of(code === "UK" ? "GB" : code);
  }

  function append(list, label, url, context) {
    if ((label + " " + context).toLowerCase().indexOf(search.value.toLowerCase().trim()) === -1) return;
    var row = document.createElement("li");
    var link = document.createElement("a");
    link.href = url;
    link.textContent = label;
    row.appendChild(link);
    row.appendChild(document.createTextNode(" · " + context));
    list.appendChild(row);
  }

  function render() {
    var now = Date.now();
    var events = report && report.schema === 1 && report.api_eligible_curated_lives;
    lives.textContent = "";
    channels.textContent = "";
    if (Array.isArray(events)) events.forEach(function (event) {
      var checked = Date.parse(event.live_api_checked_at);
      var until = Date.parse(event.expires_at);
      if (!/^[A-Za-z0-9_-]{11}$/.test(event.videoId) ||
          !/^UC[A-Za-z0-9_-]{22}$/.test(event.channelId) ||
          !(checked <= now && now < until && until - checked <= 7200000) ||
          event.identity !== "CURATED_OFFICIAL") return;
      append(lives, event.name + (event.title ? " — " + event.title : ""),
        videoUrl(event.videoId), country(event.code) + " · " + event.genre + " · Fonte: YouTube");
    });
    directory.forEach(function (entry) {
      if (!/^UC[A-Za-z0-9_-]{22}$/.test(entry.channelId)) return;
      append(channels, entry.name, "https://www.youtube.com/channel/" + entry.channelId,
        country(entry.code) + " · " + entry.genre + " · Fonte: YouTube");
    });
    status.textContent = pending ? "Consultando transmissões verificadas…" :
      lives.children.length ? "Transmissões verificadas recentemente no YouTube." :
      search.value.trim() ? "Nenhuma transmissão verificada corresponde à busca." :
      "Nenhuma transmissão verificada recentemente. Consulte os canais oficiais abaixo.";
  }

  search.addEventListener("input", render);
  read("/stream/youtube-report.json", function (value) { report = value; });
  read("/stream/youtube-channels.json", function (value) {
    if (value && Array.isArray(value.channels)) directory = value.channels;
  });
  window.setInterval(render, 30000);
}());
