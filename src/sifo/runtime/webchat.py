"""Built-in, dependency-free browser chat for the SIFO native server."""

WEB_CHAT_HTML = r'''<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#101319">
<title>SIFO AI — Native Chat</title>
<style>
:root{
 color-scheme:dark;--bg:#101319;--side:#151a22;--panel:#1b222d;--panel2:#202936;
 --line:#2c3746;--text:#edf2f8;--muted:#98a5b5;--subtle:#718096;
 --accent:#b9f36b;--accentText:#15200e;--bubble:#1b222c;--input:#151b24;
 --shadow:0 24px 70px #0008;--font:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
 --font-size:15px;--content-width:900px;
 font-family:var(--font);font-size:var(--font-size);background:var(--bg);color:var(--text)
}
:root[data-theme="light"]{
 color-scheme:light;--bg:#f4f6fa;--side:#fff;--panel:#fff;--panel2:#f0f3f8;
 --line:#e1e6ee;--text:#202a38;--muted:#657286;--subtle:#8290a3;
 --bubble:#fff;--input:#f7f9fc;--shadow:0 24px 70px #26354a20
}
@media(prefers-color-scheme:light){
 :root[data-theme="system"]{color-scheme:light;--bg:#f4f6fa;--side:#fff;--panel:#fff;--panel2:#f0f3f8;--line:#e1e6ee;--text:#202a38;--muted:#657286;--subtle:#8290a3;--bubble:#fff;--input:#f7f9fc;--shadow:0 24px 70px #26354a20}
}
:root[data-accent="blue"]{--accent:#80b9ff;--accentText:#101b2b}
:root[data-accent="violet"]{--accent:#c5a4ff;--accentText:#201536}
:root[data-accent="orange"]{--accent:#ffbd79;--accentText:#2a1909}
:root[data-font="serif"]{--font:Georgia,"Times New Roman",serif}
:root[data-font="mono"]{--font:ui-monospace,SFMono-Regular,Consolas,monospace}
:root[data-font="system"]{--font:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
*{box-sizing:border-box}
html,body{width:100%;height:100%;min-height:0;margin:0}
body{height:100vh;height:100dvh;overflow:hidden;background:var(--bg);color:var(--text);overscroll-behavior:none}
button,input,textarea,select{font:inherit}
button{cursor:pointer;color:inherit}
button:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.app{display:grid;grid-template-columns:292px minmax(0,1fr);width:100%;height:100vh;height:100dvh;min-height:0;overflow:hidden}
.side{background:var(--side);border-right:1px solid var(--line);padding:19px 15px 14px;display:flex;flex-direction:column;min-height:0;overflow:hidden;z-index:8}
.brand{display:flex;align-items:center;gap:11px;padding:2px 7px 22px}
.logo{width:38px;height:38px;flex:0 0 38px;border-radius:13px;background:var(--accent);color:var(--accentText);display:grid;place-items:center;font-weight:950;font-size:21px;box-shadow:0 8px 24px color-mix(in srgb,var(--accent) 20%,transparent)}
.brand-name{font-size:16px;font-weight:850;letter-spacing:.03em}
.brand-sub{display:block;color:var(--muted);font-size:11px;margin-top:3px}
.new{width:100%;border:1px solid var(--line);background:var(--panel2);border-radius:13px;padding:12px 13px;text-align:left;font-weight:700;display:flex;align-items:center;gap:10px;transition:.18s}
.new:hover{border-color:var(--accent);transform:translateY(-1px)}
.new-icon{width:24px;height:24px;display:grid;place-items:center;background:var(--accent);color:var(--accentText);border-radius:8px;font-size:18px}
.search-wrap{position:relative;margin-top:15px}
.search-wrap span{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--subtle);font-size:14px}
.search{width:100%;border:1px solid var(--line);background:var(--input);color:var(--text);border-radius:11px;padding:10px 11px 10px 34px;font-size:12px}
.section-head{display:flex;align-items:center;justify-content:space-between;margin:22px 5px 9px}
.label{font-size:10px;letter-spacing:.13em;color:var(--subtle);font-weight:850}
.count{font-size:10px;color:var(--subtle);background:var(--panel2);padding:3px 7px;border-radius:20px}
.tabs{display:grid;grid-template-columns:1fr 1fr;gap:5px;background:var(--panel2);padding:4px;border-radius:10px;margin-bottom:9px}
.tab{border:0;background:transparent;color:var(--muted);padding:7px 8px;border-radius:7px;font-size:11px;font-weight:700}
.tab.active{background:var(--panel);color:var(--text);box-shadow:0 1px 4px #0002}
.history{display:flex;flex-direction:column;gap:4px;overflow:auto;min-height:0;padding:0 1px 8px}
.chat-item{display:flex;align-items:center;gap:4px;border:1px solid transparent;border-radius:10px;padding:3px;background:transparent}
.chat-item.active{background:var(--panel2);border-color:var(--line)}
.chat-open{min-width:0;flex:1;border:0;background:transparent;text-align:left;padding:8px 7px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:12px}
.chat-item.active .chat-open,.chat-open:hover{color:var(--text)}
.chat-action{flex:0 0 29px;width:29px;height:29px;border:0;border-radius:8px;background:transparent;color:var(--subtle);font-size:14px;opacity:.25}
.chat-item:hover .chat-action,.chat-item:focus-within .chat-action{opacity:1}
.chat-action:hover{background:var(--panel);color:var(--accent)}
.empty-history{padding:15px 9px;color:var(--subtle);font-size:11px;line-height:1.6;text-align:center}
.side-bottom{margin-top:auto;border-top:1px solid var(--line);padding:12px 5px 1px;display:grid;gap:8px}
.local-note{display:flex;gap:8px;align-items:center;color:var(--muted);font-size:10px;line-height:1.45}
.dot{display:inline-block;width:7px;height:7px;flex:0 0 7px;border-radius:50%;background:#79d89a;box-shadow:0 0 0 4px #79d89a18}
.backup{border:0;background:transparent;text-align:left;color:var(--muted);font-size:11px;padding:7px;border-radius:8px}
.backup:hover{background:var(--panel2);color:var(--text)}
.main{display:flex;flex-direction:column;min-width:0;min-height:0;height:100%;overflow:hidden;background:var(--bg)}
.top{height:70px;flex:0 0 70px;min-width:0;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;padding:0 clamp(14px,3vw,34px);background:color-mix(in srgb,var(--bg) 92%,transparent);z-index:3}
.top-left{display:flex;align-items:center;min-width:0;gap:12px}
.top-title{font-size:14px;font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.top-sub{display:block;color:var(--muted);font-size:10px;margin-top:4px}
.top-tools{display:flex;align-items:center;gap:8px}
.status-pill{font-size:9px;color:var(--accent);background:color-mix(in srgb,var(--accent) 10%,var(--panel));border:1px solid color-mix(in srgb,var(--accent) 28%,var(--line));border-radius:30px;padding:6px 10px;font-weight:900;letter-spacing:.12em}
.icon{width:37px;height:37px;border:1px solid var(--line);background:var(--panel);border-radius:11px;display:grid;place-items:center;color:var(--muted);font-size:16px;transition:.15s}
.icon:hover{color:var(--text);border-color:var(--accent)}
.mobile{display:none}
.content{flex:1 1 auto;min-height:0;min-width:0;overflow-y:auto;overflow-x:hidden;overscroll-behavior:contain;scroll-behavior:smooth;scrollbar-gutter:stable}
.welcome{min-height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:42px 20px 70px}
.orb{width:68px;height:68px;border-radius:23px;background:linear-gradient(145deg,color-mix(in srgb,var(--accent) 70%,white),var(--accent));color:var(--accentText);display:grid;place-items:center;font-size:31px;font-weight:950;margin-bottom:24px;box-shadow:0 14px 55px color-mix(in srgb,var(--accent) 15%,transparent)}
.welcome h1{font-size:clamp(28px,4vw,43px);letter-spacing:-.045em;margin:0 0 12px;font-weight:850}
.welcome p{color:var(--muted);max-width:540px;line-height:1.7;margin:0;font-size:13px}
.suggestions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;width:min(650px,100%);margin-top:33px;text-align:left}
.suggestion{border:1px solid var(--line);background:var(--panel);border-radius:14px;padding:15px 16px;text-align:left;color:var(--muted);font-size:12px;line-height:1.5;transition:.18s}
.suggestion:hover{border-color:var(--accent);transform:translateY(-2px);background:var(--panel2)}
.suggestion strong{display:block;color:var(--text);font-size:12px;margin-bottom:5px}
.messages{width:min(var(--content-width),100%);min-height:100%;margin:0 auto;padding:32px clamp(16px,4vw,44px) 50px;display:flex;flex-direction:column;gap:25px}
.msg{display:grid;grid-template-columns:36px minmax(0,1fr);gap:13px;min-width:0;animation:appear .2s ease-out}
@keyframes appear{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
.avatar{width:34px;height:34px;border-radius:12px;background:var(--panel2);border:1px solid var(--line);display:grid;place-items:center;font-size:11px;font-weight:900;color:var(--muted)}
.msg.assistant .avatar{background:var(--accent);border-color:transparent;color:var(--accentText)}
.body{min-width:0;padding-top:3px}
.who{font-size:10px;font-weight:900;letter-spacing:.08em;color:var(--muted);margin-bottom:8px}
.text{font-size:var(--font-size);line-height:1.78;overflow-wrap:anywhere;word-break:break-word;max-width:100%;color:var(--text)}
.msg.user .text{display:inline-block;max-width:min(760px,100%);padding:12px 15px;background:var(--bubble);border:1px solid var(--line);border-radius:4px 15px 15px 15px}
.text p{margin:0 0 12px}.text p:last-child{margin-bottom:0}
.text pre{max-width:100%;max-height:60vh;background:var(--input);border:1px solid var(--line);border-radius:11px;padding:14px;overflow:auto}
.text code{font: .88em ui-monospace,SFMono-Regular,Consolas,monospace}
.text :not(pre)>code{background:var(--panel2);border:1px solid var(--line);padding:2px 5px;border-radius:5px;color:var(--accent)}
.text h2,.text h3{margin:18px 0 9px;line-height:1.35}.text ul{padding-left:22px}
.msg-tools{display:flex;gap:6px;margin-top:9px;opacity:0;transition:opacity .15s}
.msg:hover .msg-tools,.msg:focus-within .msg-tools{opacity:1}
.msg-tool{border:1px solid var(--line);background:var(--panel);color:var(--muted);border-radius:7px;padding:5px 8px;font-size:10px}
.msg-tool:hover{color:var(--text);border-color:var(--accent)}
.composer-wrap{flex:0 0 auto;position:relative;z-index:2;padding:12px 20px max(16px,env(safe-area-inset-bottom));background:linear-gradient(transparent,var(--bg) 20%)}
.composer{width:min(var(--content-width),100%);margin:auto;background:var(--input);border:1px solid var(--line);border-radius:17px;padding:10px 12px 9px;box-shadow:0 8px 28px #00000012}
.composer:focus-within{border-color:color-mix(in srgb,var(--accent) 65%,var(--line));box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 11%,transparent)}
.composer textarea{width:100%;min-height:31px;max-height:170px;resize:none;background:transparent;border:0;outline:0;color:var(--text);padding:6px 5px;font-size:14px;line-height:1.55}
.composer textarea::placeholder{color:var(--subtle)}
.compose-foot{display:flex;align-items:center;justify-content:space-between;padding:3px 2px 0}
.hint{font-size:10px;color:var(--subtle)}
.send{width:36px;height:36px;border:0;border-radius:11px;background:var(--accent);color:var(--accentText);font-size:19px;font-weight:950;transition:.15s}
.send:hover{filter:brightness(1.05);transform:translateY(-1px)}
.send:disabled{opacity:.45;cursor:wait}
.fine{text-align:center;color:var(--subtle);font-size:10px;margin:8px auto 0;max-width:850px}
.typing{color:var(--accent);letter-spacing:4px;font-size:12px;padding-top:4px;animation:pulse 1.1s infinite}
@keyframes pulse{50%{opacity:.35}}
.settings-backdrop{display:none;position:fixed;inset:0;background:#03060b88;z-index:19}
.settings-backdrop.open{display:block}
.settings{position:fixed;right:18px;top:82px;bottom:18px;width:min(370px,calc(100vw - 28px));background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:18px;z-index:20;box-shadow:var(--shadow);display:none;overflow:auto}
.settings.open{display:block;animation:appear .16s ease-out}
.settings-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:7px}
.settings-head b{font-size:15px}
.settings-intro{font-size:11px;color:var(--muted);line-height:1.6;margin:0 0 17px}
.setting-group{border-top:1px solid var(--line);padding:15px 0}
.group-title{font-size:10px;letter-spacing:.12em;color:var(--subtle);font-weight:900;margin-bottom:12px}
.setting{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:12px 0;font-size:12px;color:var(--text)}
.setting span small{display:block;color:var(--muted);font-size:10px;margin-top:3px}
.setting input[type="number"]{width:84px}
.setting input[type="range"]{width:125px;accent-color:var(--accent)}
.setting select,.setting input[type="number"]{background:var(--input);border:1px solid var(--line);border-radius:8px;color:var(--text);padding:7px 8px;font-size:11px}
.accent-options{display:flex;gap:8px}
.accent-choice{width:27px;height:27px;border-radius:50%;border:2px solid var(--line);padding:0}
.accent-choice[aria-pressed="true"]{outline:2px solid var(--text);outline-offset:2px}
.accent-choice[data-value="lime"]{background:#b9f36b}.accent-choice[data-value="blue"]{background:#80b9ff}.accent-choice[data-value="violet"]{background:#c5a4ff}.accent-choice[data-value="orange"]{background:#ffbd79}
.toast{position:fixed;left:50%;bottom:28px;transform:translate(-50%,20px);opacity:0;pointer-events:none;background:var(--panel2);border:1px solid var(--line);color:var(--text);padding:10px 14px;border-radius:10px;font-size:11px;z-index:30;box-shadow:var(--shadow);transition:.2s}
.toast.show{opacity:1;transform:translate(-50%,0)}
.mobile-overlay{display:none}
.ai-status{width:min(var(--content-width),calc(100% - 36px));margin:14px auto 0;padding:14px 16px;border:1px solid color-mix(in srgb,var(--accent) 26%,var(--line));border-radius:16px;background:linear-gradient(115deg,color-mix(in srgb,var(--accent) 9%,var(--panel)),var(--panel) 62%);box-shadow:0 12px 36px #00000012;display:grid;grid-template-columns:42px minmax(0,1fr) auto;align-items:center;gap:13px;animation:status-in .24s ease-out}
@keyframes status-in{from{opacity:0;transform:translateY(-7px)}to{opacity:1;transform:translateY(0)}}
.ai-status[hidden]{display:none}
.status-orb{width:40px;height:40px;border-radius:13px;background:var(--panel2);border:1px solid color-mix(in srgb,var(--accent) 40%,var(--line));display:grid;place-items:center;position:relative;overflow:hidden}
.status-orb:before{content:"";position:absolute;inset:-30%;background:conic-gradient(from 0deg,transparent 0 52%,var(--accent) 75%,transparent 92%);animation:spin 2.3s linear infinite}
.status-orb:after{content:"S";position:absolute;inset:3px;border-radius:10px;background:var(--panel);display:grid;place-items:center;font-weight:950;font-size:14px;color:var(--accent)}
@keyframes spin{to{transform:rotate(360deg)}}
.status-copy{min-width:0}
.status-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.status-head strong{font-size:12px;letter-spacing:.01em}
.status-live{width:7px;height:7px;border-radius:50%;background:var(--accent);box-shadow:0 0 0 4px color-mix(in srgb,var(--accent) 15%,transparent);animation:live-pulse 1.5s ease-in-out infinite}
@keyframes live-pulse{50%{opacity:.35;transform:scale(.8)}}
.status-detail{font-size:10px;color:var(--muted);margin-top:5px;overflow-wrap:anywhere}
.status-metrics{display:flex;flex-wrap:wrap;gap:12px;margin-top:8px}
.status-metric{font-size:9px;color:var(--subtle)}
.status-metric b{color:var(--text);font-variant-numeric:tabular-nums;font-size:10px;margin-left:3px}
.status-bars{display:flex;gap:3px;align-items:center;height:13px;margin-left:auto}
.status-bars i{display:block;width:3px;height:5px;border-radius:5px;background:var(--accent);animation:equalize .8s ease-in-out infinite alternate}
.status-bars i:nth-child(2){animation-delay:.12s}.status-bars i:nth-child(3){animation-delay:.24s}.status-bars i:nth-child(4){animation-delay:.36s}.status-bars i:nth-child(5){animation-delay:.48s}
@keyframes equalize{to{height:13px;opacity:.5}}
.status-track{height:3px;background:var(--panel2);border-radius:4px;overflow:hidden;margin-top:10px}
.status-track span{display:block;height:100%;width:24%;border-radius:4px;background:var(--accent);transition:width .22s ease}
.status-track span.indeterminate{width:35%;animation:track-slide 1.3s ease-in-out infinite}
@keyframes track-slide{from{transform:translateX(-110%)}to{transform:translateX(320%)}}
.status-backend{font-size:9px;color:var(--accent);border:1px solid color-mix(in srgb,var(--accent) 35%,var(--line));border-radius:20px;padding:5px 8px;white-space:nowrap}
.stop{min-height:35px;border:1px solid #a94c55;background:#3a1e27;color:#ffd9dc;border-radius:10px;padding:0 12px;font-size:11px;font-weight:800;transition:.15s}
:root[data-theme="light"] .stop{background:#fff0f1;color:#a52d3b}
.stop:hover{background:#54232f;border-color:#ff7b86}
.stop:disabled{opacity:.5;cursor:wait}
@media(max-width:820px){.ai-status{width:calc(100% - 22px);grid-template-columns:35px minmax(0,1fr);gap:10px;padding:11px 12px;margin-top:10px}.status-orb{width:34px;height:34px}.status-backend{grid-column:2;justify-self:start}.status-metrics{gap:8px}.status-bars{display:none}}
@media(prefers-reduced-motion:reduce){.status-orb:before,.status-live,.status-bars i,.status-track span.indeterminate{animation:none!important}}
@media(max-width:820px){.app{grid-template-columns:1fr}.side{position:fixed;inset:0 auto 0 0;width:min(300px,88vw);transform:translateX(-105%);transition:transform .22s;box-shadow:15px 0 50px #0008}.side.open{transform:translateX(0)}.mobile{display:grid}.top{height:60px;flex-basis:60px;padding:0 13px}.top-left{gap:8px}.top-tools{gap:6px}.status-pill{display:none}.messages{width:100%;padding:24px 14px 38px;gap:21px}.composer-wrap{padding:9px 11px max(12px,env(safe-area-inset-bottom))}.welcome{padding:34px 17px 50px}.suggestions{grid-template-columns:1fr;max-width:480px}.settings{right:10px;top:68px;bottom:10px}.msg-tools{opacity:1}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}
</style>
</head>
<body>
<div class="app">
 <aside class="side" id="side">
  <div class="brand"><div class="logo">S</div><div><div class="brand-name">SIFO AI</div><span class="brand-sub">Native Intelligence</span></div></div>
  <button class="new" id="new"><span class="new-icon">＋</span><span>Percakapan baru</span></button>
  <div class="search-wrap"><span>⌕</span><input class="search" id="search" type="search" placeholder="Cari percakapan..." aria-label="Cari percakapan"></div>
  <div class="section-head"><span class="label">PERCAKAPAN</span><span class="count" id="chatCount">0</span></div>
  <div class="tabs"><button class="tab active" id="activeTab" type="button">Aktif</button><button class="tab" id="hiddenTab" type="button">Disembunyikan</button></div>
  <div class="history" id="history"></div>
  <div class="side-bottom">
   <div class="local-note"><i class="dot"></i><span>Data chat disimpan lokal. Menyembunyikan chat tidak menghapus isinya.</span></div>
   <button class="backup" id="export">⇩　Ekspor cadangan percakapan</button>
  </div>
 </aside>
 <main class="main">
  <header class="top">
   <div class="top-left">
    <button class="icon mobile" id="menu" type="button" aria-label="Buka menu">☰</button>
    <div style="min-width:0"><div class="top-title" id="topTitle">SIFO Assistant</div><span class="top-sub">OLMo 3 · Stage 4 Instruct · Local runtime · No Ollama daemon</span></div>
    <span class="status-pill">LOCAL AI</span>
   </div>
   <div class="top-tools"><button class="icon" id="settingsBtn" type="button" title="Pengaturan tampilan dan model" aria-label="Pengaturan">⚙</button></div>
  </header>
  <div class="ai-status" id="aiStatus" hidden aria-live="polite" aria-atomic="true">
   <div class="status-orb" aria-hidden="true"></div>
   <div class="status-copy">
    <div class="status-head"><span class="status-live" id="statusLive"></span><strong id="activityTitle">Menyiapkan AI</strong><span class="status-bars" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span></div>
    <div class="status-detail" id="activityDetail">Menghubungkan ke runtime lokal…</div>
    <div class="status-metrics">
     <span class="status-metric">Waktu<b id="metricElapsed">0.0 s</b></span>
     <span class="status-metric">Prompt<b id="metricPrompt">0 / 0</b></span>
     <span class="status-metric">Token jawaban<b id="metricGenerated">0</b></span>
     <span class="status-metric">Model<b id="metricModel">OLMo 3 1B</b></span>
    </div>
    <div class="status-track"><span class="indeterminate" id="statusProgress"></span></div>
   </div>
   <span class="status-backend" id="backendLabel">CPU · LOCAL</span>
  </div>
  <section class="content" id="content">
   <div class="welcome" id="welcome">
    <div class="orb">S</div>
    <h1>Ada yang bisa SIFO bantu?</h1>
    <p>Asisten AI lokal yang berjalan di perangkatmu. Mulai percakapan, jelajahi ide, atau pecahkan masalah bersama SIFO.</p>
    <div class="suggestions">
     <button class="suggestion" data-prompt="Jelaskan konsep SQLite dengan contoh sederhana."><strong>Pelajari sesuatu</strong>Memahami konsep teknis dengan bahasa sederhana</button>
     <button class="suggestion" data-prompt="Bantu saya debug kode Python berikut:"><strong>Tulis dan debug kode</strong>Telusuri masalah pemrograman selangkah demi selangkah</button>
     <button class="suggestion" data-prompt="Buat rencana belajar Linux yang praktis dan bertahap."><strong>Buat sebuah rencana</strong>Ubah tujuan menjadi langkah yang jelas</button>
     <button class="suggestion" data-prompt="Rangkum hal penting tentang AI inference lokal."><strong>Jelajahi ide</strong>Pelajari AI dan teknologi lokal</button>
    </div>
   </div>
   <div class="messages" id="messages" hidden></div>
  </section>
  <div class="composer-wrap">
   <form class="composer" id="form">
    <textarea id="prompt" rows="1" placeholder="Kirim pesan ke SIFO..." aria-label="Pesan untuk SIFO"></textarea>
    <div class="compose-foot"><span class="hint" id="composerHint">Enter untuk mengirim · Shift + Enter untuk baris baru</span><button class="stop" id="stop" type="button" hidden>■　Stop</button><button class="send" id="send" type="submit" aria-label="Kirim pesan">↑</button></div>
   </form>
   <div class="fine">SIFO dapat membuat kesalahan. Periksa kembali informasi penting.</div>
  </div>
 </main>
</div>
<div class="settings-backdrop" id="settingsBackdrop"></div>
<aside class="settings" id="settings" aria-label="Pengaturan SIFO">
 <div class="settings-head"><b>Pengaturan SIFO</b><button class="icon" id="closeSettings" type="button" aria-label="Tutup pengaturan">×</button></div>
 <p class="settings-intro">Atur tampilan chat dan parameter generasi. Preferensi ini disimpan di browser ini.</p>
 <div class="setting-group">
  <div class="group-title">TAMPILAN</div>
  <label class="setting"><span>Tema<small>Pilih mode terang, gelap, atau ikuti sistem</small></span><select id="theme"><option value="dark">Gelap</option><option value="light">Terang</option><option value="system">Sesuai sistem</option></select></label>
  <div class="setting"><span>Warna aksen</span><div class="accent-options"><button class="accent-choice" type="button" data-value="lime" aria-label="Hijau" aria-pressed="true"></button><button class="accent-choice" type="button" data-value="blue" aria-label="Biru" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="violet" aria-label="Ungu" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="orange" aria-label="Oranye" aria-pressed="false"></button></div></div>
  <label class="setting"><span>Jenis font</span><select id="font"><option value="system">System UI</option><option value="serif">Serif</option><option value="mono">Monospace</option></select></label>
  <label class="setting"><span>Ukuran font <small id="fontValue">15 px</small></span><input id="fontSize" type="range" min="13" max="21" step="1" value="15"></label>
 </div>
 <div class="setting-group">
  <div class="group-title">GENERASI AI</div>
  <label class="setting"><span>Temperature</span><input id="temp" type="number" min="0" max="2" step=".1" value=".7"></label>
  <label class="setting"><span>Max new tokens</span><input id="tokens" type="number" min="1" max="1024" step="16" value="256"></label>
  <label class="setting"><span>Top-p</span><input id="topP" type="number" min=".01" max="1" step=".05" value=".95"></label>
 </div>
 <div class="setting-group"><div class="group-title">PRIVASI & DATA</div><p class="settings-intro">Tombol hapus pada daftar chat hanya menyembunyikan percakapan. Isi chat tetap disimpan di penyimpanan browser dan ikut dalam ekspor cadangan.</p></div>
</aside>
<div class="toast" id="toast" role="status" aria-live="polite"></div>
<script>
(()=> {
 const MODEL="sifo/olmo3:stage4",CHAT_KEY="sifo-webchat-v1",PREF_KEY="sifo-webchat-prefs-v1";
 const $=id=>document.getElementById(id);
 let chats=[],active=null,busy=false,showHidden=false,toastTimer=null;
 let activeRequestId=null,requestController=null,statusPoller=null,requestStartedAt=0,stopRequested=false;
 const defaults={theme:"dark",accent:"lime",font:"system",fontSize:15,temperature:.7,topP:.95,tokens:256};
 let prefs={...defaults};
 const id=()=>Date.now().toString(36)+Math.random().toString(36).slice(2,7);
 function notify(message){const el=$("toast");el.textContent=message;el.classList.add("show");clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.classList.remove("show"),2400)}
 function save(){try{localStorage.setItem(CHAT_KEY,JSON.stringify(chats));return true}catch(e){notify("Penyimpanan browser penuh. Ekspor cadangan chat.");return false}}
 function savePrefs(){try{localStorage.setItem(PREF_KEY,JSON.stringify(prefs))}catch{}}
 function current(){return chats.find(c=>c.id===active)}
 function esc(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
 function md(s){let blocks=[];s=esc(s);s=s.replace(new RegExp(String.fromCharCode(96,96,96)+"([\\w+-]*)\\n?([\\s\\S]*?)"+String.fromCharCode(96,96,96),"g"),(_,l,c)=>{blocks.push("<pre><code>"+c.replace(/\n$/,"")+"</code></pre>");return "%%B"+(blocks.length-1)+"%%"});s=s.replace(/^### (.*)$/gm,"<h3>$1</h3>").replace(/^## (.*)$/gm,"<h2>$1</h2>").replace(/\*\*(.+?)\*\*/g,"<strong>$1</strong>").replace(/\*([^*]+)\*/g,"<em>$1</em>").replace(new RegExp(String.fromCharCode(96)+"([^"+String.fromCharCode(96)+"]+)"+String.fromCharCode(96),"g"),"<code>$1</code>").replace(/^- (.*)$/gm,"<li>$1</li>").replace(/(?:<li>.*<\/li>\n?)+/g,m=>"<ul>"+m+"</ul>");s=s.split(/\n{2,}/).map(p=>/^<(h[23]|ul|pre)/.test(p)||/^%%B\d+%%$/.test(p)?p:"<p>"+p.replace(/\n/g,"<br>")+"</p>").join("");return s.replace(/%%B(\d+)%%/g,(_,n)=>blocks[+n]||"")}
 function title(c){let m=(c.messages||[]).find(x=>x.role==="user");if(!m)return "Percakapan baru";let t=m.content.replace(/\s+/g," ").trim();return t.slice(0,42)+(t.length>42?"…":"")}
 function scrollToLatest(){const panel=$("content");requestAnimationFrame(()=>{panel.scrollTop=panel.scrollHeight;requestAnimationFrame(()=>{panel.scrollTop=panel.scrollHeight})})}
 function setBusyUI(value){$("stop").hidden=!value;$("send").hidden=value;$("send").disabled=value;$("composerHint").textContent=value?"SIFO sedang bekerja — tekan Stop untuk membatalkan":"Enter untuk mengirim · Shift + Enter untuk baris baru";$("stop").disabled=false;$("stop").textContent="■　Stop"}
 function updateActivity(data){if(!data)return;const phases={starting:["Menyiapkan AI","Menyiapkan permintaan ke runtime lokal"],preparing:["Menyiapkan percakapan","Menyusun template percakapan"],tokenizing:["Menganalisis prompt","Menghitung token masukan"],prefill:["Memahami konteks","Memproses token prompt dan membangun KV cache"],generating:["Menghasilkan jawaban","SIFO sedang menyusun respons token demi token"],cancelling:["Menghentikan AI","Menunggu operasi aktif mencapai titik aman"],cancelled:["Generasi dihentikan","Permintaan berhenti diterima oleh runtime"],complete:["Jawaban selesai","SIFO selesai memproses permintaan"]};const phase=data.phase||"starting";const fallback=phases[phase]||["Memproses permintaan",data.detail||"Runtime SIFO sedang bekerja"];$("activityTitle").textContent=fallback[0];$("activityDetail").textContent=data.detail||fallback[1];$("metricElapsed").textContent=(Number(data.elapsed_seconds)||((Date.now()-requestStartedAt)/1000)).toFixed(1)+" s";$("metricPrompt").textContent=(Number(data.processed_prompt_tokens)||0)+" / "+(Number(data.prompt_tokens)||0);$("metricGenerated").textContent=String(Number(data.generated_tokens)||0);$("metricModel").textContent=data.model||"OLMo 3 1B";$("backendLabel").textContent=(data.backend||"Native")+" · LOCAL";const bar=$("statusProgress");if(phase==="prefill"&&Number(data.prompt_tokens)>0){bar.classList.remove("indeterminate");bar.style.width=Math.min(100,(Number(data.processed_prompt_tokens)||0)/Number(data.prompt_tokens)*100)+"%"}else{bar.classList.add("indeterminate");bar.style.width="35%"}$("statusLive").style.opacity=phase==="cancelling"||phase==="cancelled"?"0.4":"1"}
 async function pollActivity(){if(!activeRequestId)return;try{const r=await fetch("/api/status?request_id="+encodeURIComponent(activeRequestId),{cache:"no-store"});if(r.ok){const data=await r.json();if(data.known)updateActivity(data)}}catch{}}
 function startActivity(){const panel=$("aiStatus");panel.hidden=false;requestStartedAt=Date.now();updateActivity({phase:"starting",backend:"Native",model:"OLMo 3 1B",elapsed_seconds:0});clearInterval(statusPoller);pollActivity();statusPoller=setInterval(()=>{if(!busy)return;pollActivity();$("metricElapsed").textContent=((Date.now()-requestStartedAt)/1000).toFixed(1)+" s"},500)}
 function finishActivity(){clearInterval(statusPoller);statusPoller=null;$("aiStatus").hidden=true;activeRequestId=null;requestController=null;stopRequested=false}
 async function stopGeneration(){if(!busy||!activeRequestId)return;stopRequested=true;$("stop").disabled=true;$("stop").textContent="Menghentikan…";updateActivity({phase:"cancelling",detail:"Permintaan Stop dikirim ke runtime SIFO",backend:$("backendLabel").textContent.split(" · ")[0]});try{await fetch("/api/cancel",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({request_id:activeRequestId})})}catch{}if(requestController)requestController.abort()}
 function applyPrefs(){const root=document.documentElement;root.dataset.theme=prefs.theme;root.dataset.accent=prefs.accent;root.dataset.font=prefs.font;root.style.setProperty("--font-size",prefs.fontSize+"px");$("theme").value=prefs.theme;$("font").value=prefs.font;$("fontSize").value=prefs.fontSize;$("fontValue").textContent=prefs.fontSize+" px";document.querySelectorAll(".accent-choice").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.value===prefs.accent)));$("temp").value=prefs.temperature;$("topP").value=prefs.topP;$("tokens").value=prefs.tokens}
 function renderHistory(){const h=$("history");h.innerHTML="";const term=$("search").value.trim().toLowerCase();const visible=chats.filter(c=>Boolean(c.hidden)===showHidden).filter(c=>!term||title(c).toLowerCase().includes(term));$("chatCount").textContent=String(visible.length);$("activeTab").classList.toggle("active",!showHidden);$("hiddenTab").classList.toggle("active",showHidden);
  if(!visible.length){const empty=document.createElement("div");empty.className="empty-history";empty.textContent=term?"Tidak ada percakapan yang cocok.":(showHidden?"Belum ada chat yang disembunyikan.":"Belum ada percakapan. Mulai chat baru.");h.append(empty);return}
  visible.forEach(c=>{const row=document.createElement("div");row.className="chat-item"+(c.id===active?" active":"");const open=document.createElement("button");open.type="button";open.className="chat-open";open.textContent=title(c);open.title=title(c);open.onclick=()=>{active=c.id;render();$("side").classList.remove("open")};const action=document.createElement("button");action.type="button";action.className="chat-action";action.textContent=showHidden?"↶":"×";action.title=showHidden?"Pulihkan percakapan":"Hapus dari daftar (data tetap disimpan)";action.setAttribute("aria-label",action.title);action.onclick=()=>{if(showHidden)restoreChat(c.id);else hideChat(c.id)};row.append(open,action);h.append(row)})
 }
 function render(){renderHistory();const c=current(),w=$("welcome"),m=$("messages");$("topTitle").textContent=c?title(c):"SIFO Assistant";if(!c||!c.messages||!c.messages.length){w.hidden=false;m.hidden=true;return}w.hidden=true;m.hidden=false;m.innerHTML="";
  c.messages.forEach((x,index)=>{const row=document.createElement("article");row.className="msg "+(x.role==="assistant"?"assistant":"user");const av=document.createElement("div");av.className="avatar";av.textContent=x.role==="assistant"?"S":"K";const body=document.createElement("div");body.className="body";const who=document.createElement("div");who.className="who";who.textContent=x.role==="assistant"?"SIFO":"KAMU";const txt=document.createElement("div");txt.className="text";txt.innerHTML=md(x.content);body.append(who,txt);
   const tools=document.createElement("div");tools.className="msg-tools";const copy=document.createElement("button");copy.className="msg-tool";copy.type="button";copy.textContent="Salin";copy.onclick=()=>copyText(x.content);tools.append(copy);body.append(tools);row.append(av,body);m.append(row)
  });
  if(busy){const row=document.createElement("div");row.className="msg assistant";row.innerHTML='<div class="avatar">S</div><div class="body"><div class="who">SIFO</div><div class="typing">● ● ●</div></div>';m.append(row)}scrollToLatest()
 }
 function fresh(){if(busy)return;const c={id:id(),messages:[],createdAt:new Date().toISOString(),hidden:false};chats.unshift(c);active=c.id;showHidden=false;save();render();$("prompt").focus()}
 function hideChat(chatId){const c=chats.find(x=>x.id===chatId);if(!c)return;c.hidden=true;c.hiddenAt=new Date().toISOString();if(active===chatId)active=null;save();render();notify("Chat disembunyikan. Isi percakapan tetap tersimpan.")}
 function restoreChat(chatId){const c=chats.find(x=>x.id===chatId);if(!c)return;c.hidden=false;delete c.hiddenAt;showHidden=false;active=chatId;save();render();notify("Percakapan dipulihkan.")}
 function resize(){const t=$("prompt");t.style.height="auto";t.style.height=Math.min(t.scrollHeight,170)+"px"}
 async function copyText(value){try{await navigator.clipboard.writeText(value);notify("Teks disalin.")}catch{notify("Clipboard tidak tersedia di browser ini.")}}
 function exportChats(){const payload={format:"sifo-chat-backup-v1",exportedAt:new Date().toISOString(),conversations:chats};const blob=new Blob([JSON.stringify(payload,null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="sifo-chat-backup-"+new Date().toISOString().slice(0,10)+".json";document.body.append(a);a.click();a.remove();URL.revokeObjectURL(url);notify("Cadangan semua percakapan berhasil diekspor.")}
 function openSettings(){ $("settings").classList.add("open");$("settingsBackdrop").classList.add("open")}
 function closeSettings(){ $("settings").classList.remove("open");$("settingsBackdrop").classList.remove("open")}
 async function send(value){value=value.trim();if(!value||busy)return;if(!active)fresh();let c=current();if(!c)return;if(c.hidden){c.hidden=false;delete c.hiddenAt;showHidden=false}c.messages.push({role:"user",content:value});save();$("prompt").value="";resize();busy=true;stopRequested=false;activeRequestId=id();requestController=new AbortController();setBusyUI(true);startActivity();render();
  try{const r=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},signal:requestController.signal,body:JSON.stringify({request_id:activeRequestId,model:MODEL,messages:c.messages.map(m=>({role:m.role,content:m.content})),stream:false,options:{temperature:Math.max(0,Math.min(2,Number($("temp").value)||.7)),top_p:Math.max(.01,Math.min(1,Number($("topP").value)||.95)),num_predict:Math.max(1,Math.min(1024,Number($("tokens").value)||256))}})});const data=await r.json();if(!r.ok)throw Error(data.error||"HTTP "+r.status);const answer=data.message&&data.message.content;if(typeof answer!=="string")throw Error("Respons SIFO tidak valid");if(answer)c.messages.push({role:"assistant",content:answer});if(data.cancelled)c.messages.push({role:"assistant",content:"Generasi dihentikan."})}
  catch(e){if(stopRequested||e.name==="AbortError"){c.messages.push({role:"assistant",content:"Generasi dihentikan atas permintaanmu."})}else{c.messages.push({role:"assistant",content:"Permintaan gagal: "+String(e.message||e)+". Periksa apakah server SIFO berjalan dan database model tersedia."})}}
  save();busy=false;setBusyUI(false);finishActivity();render()
 }
 $("new").onclick=fresh;$("form").onsubmit=e=>{e.preventDefault();send($("prompt").value)};$("stop").onclick=stopGeneration;$("prompt").oninput=resize;$("prompt").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();$("form").requestSubmit()}};
 $("settingsBtn").onclick=openSettings;$("closeSettings").onclick=closeSettings;$("settingsBackdrop").onclick=closeSettings;$("menu").onclick=()=>$("side").classList.toggle("open");$("export").onclick=exportChats;$("search").oninput=renderHistory;
 $("activeTab").onclick=()=>{showHidden=false;if(current()&&current().hidden)active=null;render()};$("hiddenTab").onclick=()=>{showHidden=true;if(current()&&!current().hidden)active=null;render()};
 document.querySelectorAll("[data-prompt]").forEach(b=>b.onclick=()=>{$("prompt").value=b.dataset.prompt;$("prompt").focus();resize()});
 $("theme").onchange=()=>{prefs.theme=$("theme").value;applyPrefs();savePrefs()};$("font").onchange=()=>{prefs.font=$("font").value;applyPrefs();savePrefs()};$("fontSize").oninput=()=>{prefs.fontSize=Number($("fontSize").value);applyPrefs();savePrefs()};
 document.querySelectorAll(".accent-choice").forEach(b=>b.onclick=()=>{prefs.accent=b.dataset.value;applyPrefs();savePrefs()});
 ["temp","topP","tokens"].forEach((key)=>$(key).onchange=()=>{const v=Number($(key).value);if(!Number.isFinite(v))return;if(key==="temp")prefs.temperature=Math.max(0,Math.min(2,v));if(key==="topP")prefs.topP=Math.max(.01,Math.min(1,v));if(key==="tokens")prefs.tokens=Math.max(1,Math.min(1024,Math.round(v)));applyPrefs();savePrefs()});
 window.addEventListener("resize",scrollToLatest,{passive:true});if(window.visualViewport)window.visualViewport.addEventListener("resize",scrollToLatest,{passive:true});
 try{const parsed=JSON.parse(localStorage.getItem(CHAT_KEY)||"[]");if(Array.isArray(parsed))chats=parsed.map(c=>({...c,hidden:Boolean(c.hidden),messages:Array.isArray(c.messages)?c.messages:[]}))}catch{chats=[]}
 try{const stored=JSON.parse(localStorage.getItem(PREF_KEY)||"{}");prefs={...defaults,...(stored&&typeof stored==="object"?stored:{})}}catch{prefs={...defaults}}
 applyPrefs();render()
})();
</script>
</body>
</html>'''
