"""Built-in, dependency-free browser chat for the SIFO native server."""

WEB_CHAT_HTML = r'''<!doctype html>
<html lang="en">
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
 --shadow:0 24px 70px #0008;--font:system-ui,"Noto Sans","DejaVu Sans",sans-serif;
 --font-size:15px;--ui-font-scale:1;--content-width:900px;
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
.logo{width:38px;height:38px;flex:0 0 38px;border-radius:13px;background:var(--accent);color:var(--accentText);display:grid;place-items:center;font-weight:950;font-size:calc(21px * var(--ui-font-scale,1));box-shadow:0 8px 24px color-mix(in srgb,var(--accent) 20%,transparent)}
.brand-name{font-size:calc(16px * var(--ui-font-scale,1));font-weight:850;letter-spacing:.03em}
.brand-sub{display:block;color:var(--muted);font-size:calc(11px * var(--ui-font-scale,1));margin-top:3px}
.new{width:100%;border:1px solid var(--line);background:var(--panel2);border-radius:13px;padding:12px 13px;text-align:left;font-weight:700;display:flex;align-items:center;gap:10px;transition:.18s}
.new:hover{border-color:var(--accent);transform:translateY(-1px)}
.new-icon{width:24px;height:24px;display:grid;place-items:center;background:var(--accent);color:var(--accentText);border-radius:8px;font-size:calc(18px * var(--ui-font-scale,1))}
.search-wrap{position:relative;margin-top:15px}
.search-wrap span{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--subtle);font-size:calc(14px * var(--ui-font-scale,1))}
.search{width:100%;border:1px solid var(--line);background:var(--input);color:var(--text);border-radius:11px;padding:10px 11px 10px 34px;font-size:calc(12px * var(--ui-font-scale,1))}
.section-head{display:flex;align-items:center;justify-content:space-between;margin:22px 5px 9px}
.label{font-size:calc(10px * var(--ui-font-scale,1));letter-spacing:.13em;color:var(--subtle);font-weight:850}
.count{font-size:calc(10px * var(--ui-font-scale,1));color:var(--subtle);background:var(--panel2);padding:3px 7px;border-radius:20px}
.tabs{display:grid;grid-template-columns:1fr 1fr;gap:5px;background:var(--panel2);padding:4px;border-radius:10px;margin-bottom:9px}
.tab{border:0;background:transparent;color:var(--muted);padding:7px 8px;border-radius:7px;font-size:calc(11px * var(--ui-font-scale,1));font-weight:700}
.tab.active{background:var(--panel);color:var(--text);box-shadow:0 1px 4px #0002}
.history{display:flex;flex-direction:column;gap:4px;overflow:auto;min-height:0;padding:0 1px 8px}
.chat-item{display:flex;align-items:center;gap:4px;border:1px solid transparent;border-radius:10px;padding:3px;background:transparent}
.chat-item.active{background:var(--panel2);border-color:var(--line)}
.chat-open{min-width:0;flex:1;border:0;background:transparent;text-align:left;padding:8px 7px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:calc(12px * var(--ui-font-scale,1))}
.chat-item.active .chat-open,.chat-open:hover{color:var(--text)}
.chat-action{flex:0 0 29px;width:29px;height:29px;border:0;border-radius:8px;background:transparent;color:var(--subtle);font-size:calc(14px * var(--ui-font-scale,1));opacity:.25}
.chat-item:hover .chat-action,.chat-item:focus-within .chat-action{opacity:1}
.chat-action:hover{background:var(--panel);color:var(--accent)}
.empty-history{padding:15px 9px;color:var(--subtle);font-size:calc(11px * var(--ui-font-scale,1));line-height:1.6;text-align:center}
.side-bottom{margin-top:auto;border-top:1px solid var(--line);padding:12px 5px 1px;display:grid;gap:8px}
.local-note{display:flex;gap:8px;align-items:center;color:var(--muted);font-size:calc(10px * var(--ui-font-scale,1));line-height:1.45}
.dot{display:inline-block;width:7px;height:7px;flex:0 0 7px;border-radius:50%;background:#79d89a;box-shadow:0 0 0 4px #79d89a18}
.backup{border:0;background:transparent;text-align:left;color:var(--muted);font-size:calc(11px * var(--ui-font-scale,1));padding:7px;border-radius:8px}
.backup:hover{background:var(--panel2);color:var(--text)}
.main{display:flex;flex-direction:column;min-width:0;min-height:0;height:100%;overflow:hidden;background:var(--bg)}
.top{height:70px;flex:0 0 70px;min-width:0;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;padding:0 clamp(14px,3vw,34px);background:color-mix(in srgb,var(--bg) 92%,transparent);z-index:3}
.top-left{display:flex;align-items:center;min-width:0;gap:12px}
.top-title{font-size:calc(14px * var(--ui-font-scale,1));font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.top-sub{display:block;color:var(--muted);font-size:calc(10px * var(--ui-font-scale,1));margin-top:4px}
.top-tools{display:flex;align-items:center;gap:8px}
.status-pill{font-size:calc(9px * var(--ui-font-scale,1));color:var(--accent);background:color-mix(in srgb,var(--accent) 10%,var(--panel));border:1px solid color-mix(in srgb,var(--accent) 28%,var(--line));border-radius:30px;padding:6px 10px;font-weight:900;letter-spacing:.12em}
.icon{width:37px;height:37px;border:1px solid var(--line);background:var(--panel);border-radius:11px;display:grid;place-items:center;color:var(--muted);font-size:calc(16px * var(--ui-font-scale,1));transition:.15s}
.icon:hover{color:var(--text);border-color:var(--accent)}
.mobile{display:none}
.content{flex:1 1 auto;min-height:0;min-width:0;overflow-y:auto;overflow-x:hidden;overscroll-behavior:contain;scroll-behavior:smooth;scrollbar-gutter:stable}
.welcome{min-height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:42px 20px 70px}
.orb{width:68px;height:68px;border-radius:23px;background:linear-gradient(145deg,color-mix(in srgb,var(--accent) 70%,white),var(--accent));color:var(--accentText);display:grid;place-items:center;font-size:calc(31px * var(--ui-font-scale,1));font-weight:950;margin-bottom:24px;box-shadow:0 14px 55px color-mix(in srgb,var(--accent) 15%,transparent)}
.welcome h1{font-size:clamp(28px,4vw,43px);letter-spacing:-.045em;margin:0 0 12px;font-weight:850}
.welcome p{color:var(--muted);max-width:540px;line-height:1.7;margin:0;font-size:calc(13px * var(--ui-font-scale,1))}
.suggestions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;width:min(650px,100%);margin-top:33px;text-align:left}
.suggestion{border:1px solid var(--line);background:var(--panel);border-radius:14px;padding:15px 16px;text-align:left;color:var(--muted);font-size:calc(12px * var(--ui-font-scale,1));line-height:1.5;transition:.18s}
.suggestion:hover{border-color:var(--accent);transform:translateY(-2px);background:var(--panel2)}
.suggestion strong{display:block;color:var(--text);font-size:calc(12px * var(--ui-font-scale,1));margin-bottom:5px}
.messages{width:min(var(--content-width),100%);min-height:100%;margin:0 auto;padding:32px clamp(16px,4vw,44px) 50px;display:flex;flex-direction:column;gap:25px}
.welcome[hidden],.messages[hidden]{display:none!important}
.msg{display:grid;grid-template-columns:36px minmax(0,1fr);gap:13px;min-width:0;animation:appear .2s ease-out}
@keyframes appear{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
.avatar{width:34px;height:34px;border-radius:12px;background:var(--panel2);border:1px solid var(--line);display:grid;place-items:center;font-size:calc(11px * var(--ui-font-scale,1));font-weight:900;color:var(--muted)}
.msg.assistant .avatar{background:var(--accent);border-color:transparent;color:var(--accentText)}
.body{min-width:0;padding-top:3px}
.who{font-size:calc(10px * var(--ui-font-scale,1));font-weight:900;letter-spacing:.08em;color:var(--muted);margin-bottom:8px}
.text{font-size:var(--font-size);line-height:1.78;overflow-wrap:anywhere;word-break:break-word;max-width:100%;color:var(--text)}.text.stream-live{white-space:pre-wrap}
.msg.user .text{display:inline-block;max-width:min(760px,100%);padding:12px 15px;background:var(--bubble);border:1px solid var(--line);border-radius:4px 15px 15px 15px}
.text p{margin:0 0 12px}.text p:last-child{margin-bottom:0}
.text pre{max-width:100%;max-height:60vh;background:var(--input);border:1px solid var(--line);border-radius:11px;padding:14px;overflow:auto}
.text code{font: .88em ui-monospace,SFMono-Regular,Consolas,monospace}
.text :not(pre)>code{background:var(--panel2);border:1px solid var(--line);padding:2px 5px;border-radius:5px;color:var(--accent)}
.text h2,.text h3{margin:18px 0 9px;line-height:1.35}.text ul{padding-left:22px}
.text h1,.text h2,.text h3,.text h4,.text h5,.text h6{line-height:1.3;letter-spacing:-.015em;margin:1.25em 0 .55em}
.text h1{font-size:1.55em}.text h2{font-size:1.35em}.text h3{font-size:1.16em}.text h4,.text h5,.text h6{font-size:1.04em}
.text p{margin:0 0 1em;line-height:1.82}.text p:last-child{margin-bottom:0}
.text ul,.text ol{padding-left:1.5em;margin:.45em 0 1.05em}.text li{padding-left:.18em;line-height:1.72}.text li+li{margin-top:.28em}
.text blockquote{margin:1em 0;padding:.7em 1em;border-left:3px solid var(--accent);background:var(--panel2);border-radius:0 9px 9px 0;color:var(--muted)}
.text hr{border:0;border-top:1px solid var(--line);margin:1.4em 0}
.text a{color:var(--accent);text-decoration:underline;text-underline-offset:2px}
.markdown-table-wrap{max-width:100%;overflow-x:auto;margin:1em 0;border:1px solid var(--line);border-radius:10px}
.wikipro-toc{float:right;width:min(48%,360px);max-width:100%;margin:0 0 1em 1em;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--panel2);font-size:.9em}
.wikipro-toc .markdown-table-wrap{margin:0;border:0;border-radius:0;overflow-x:visible}
.wikipro-toc table{font-size:.92em}
@media(max-width:640px){.wikipro-toc{float:none;width:auto;margin:1em 0}.wikipro-toc .markdown-table-wrap{overflow-x:auto}}
.text table{width:100%;border-collapse:collapse;font-size:.94em}
.text th,.text td{padding:9px 11px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
.text th{background:var(--panel2);font-weight:800}.text tr:last-child td{border-bottom:0}
.message-char-count{margin-top:7px;color:var(--subtle);font-size:calc(10px * var(--ui-font-scale,1));font-variant-numeric:tabular-nums}
.msg-tools{display:flex;gap:6px;margin-top:9px;opacity:0;transition:opacity .15s}
.msg:hover .msg-tools,.msg:focus-within .msg-tools{opacity:1}
.msg-tool{border:1px solid var(--line);background:var(--panel);color:var(--muted);border-radius:7px;padding:5px 8px;font-size:calc(10px * var(--ui-font-scale,1))}
.msg-tool:hover{color:var(--text);border-color:var(--accent)}
.composer-wrap{flex:0 0 auto;position:relative;z-index:2;padding:12px 20px max(16px,env(safe-area-inset-bottom));background:linear-gradient(transparent,var(--bg) 20%)}
.composer{width:min(var(--content-width),100%);margin:auto;background:var(--input);border:1px solid var(--line);border-radius:17px;padding:10px 12px 9px;box-shadow:0 8px 28px #00000012}
.composer:focus-within{border-color:color-mix(in srgb,var(--accent) 65%,var(--line));box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 11%,transparent)}
.composer textarea{width:100%;min-height:31px;max-height:170px;resize:none;background:transparent;border:0;outline:0;color:var(--text);padding:6px 5px;font-size:calc(14px * var(--ui-font-scale,1));line-height:1.55}
.attach-toolbar{display:flex;align-items:center;gap:10px;padding:1px 2px 8px;flex-wrap:wrap}
.attach-button{border:1px solid var(--line);background:var(--panel);color:var(--muted);border-radius:9px;padding:7px 10px;font-size:calc(10px * var(--ui-font-scale,1));font-weight:800}
.attach-button:hover{color:var(--accent);border-color:var(--accent)}
.attach-hint{font-size:calc(9px * var(--ui-font-scale,1));color:var(--subtle)}
.attachment-tray{display:flex;gap:7px;flex-wrap:wrap;padding:0 2px 8px}
.attachment-tray[hidden]{display:none}
.file-chip{display:flex;align-items:center;gap:8px;min-width:0;max-width:100%;padding:7px 9px;border:1px solid var(--line);border-radius:10px;background:var(--panel);font-size:calc(10px * var(--ui-font-scale,1));color:var(--text)}
.file-chip-name{min-width:0;max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:750}
.file-chip-meta{font-size:calc(9px * var(--ui-font-scale,1));color:var(--subtle)}
.file-chip-remove{border:0;background:transparent;color:var(--muted);padding:2px 4px;font-size:calc(14px * var(--ui-font-scale,1))}
.file-chip-remove:hover{color:#ff7b86}
.message-attachments{display:grid;gap:8px;margin-top:10px;max-width:min(560px,100%)}
.message-attachment{border:1px solid var(--line);background:var(--panel);border-radius:11px;padding:10px;min-width:0}
.message-attachment-head{display:flex;align-items:center;gap:8px;min-width:0}
.message-attachment-link{color:var(--text);font-size:calc(11px * var(--ui-font-scale,1));font-weight:800;overflow-wrap:anywhere;text-decoration:none}
.message-attachment-link:hover{color:var(--accent)}
.message-attachment-note{font-size:calc(9px * var(--ui-font-scale,1));line-height:1.5;color:var(--subtle);margin-top:5px}
.message-attachment-preview{display:block;max-width:100%;max-height:300px;margin-top:8px;border-radius:8px;background:var(--panel2)}
.message-attachment-preview audio{width:100%}
.message-attachment-preview video{max-width:100%;max-height:300px}
.message-attachment-delete{border:1px solid var(--line);background:transparent;color:var(--muted);border-radius:7px;padding:4px 7px;font-size:calc(9px * var(--ui-font-scale,1));margin-left:auto;flex:0 0 auto}
.message-attachment-delete:hover{border-color:#ff7b86;color:#ff7b86}
.composer textarea::placeholder{color:var(--subtle)}
.compose-foot{display:flex;align-items:center;justify-content:space-between;padding:3px 2px 0}
.hint{font-size:calc(10px * var(--ui-font-scale,1));color:var(--subtle)}
.send{width:36px;height:36px;border:0;border-radius:11px;background:var(--accent);color:var(--accentText);font-size:calc(19px * var(--ui-font-scale,1));font-weight:950;transition:.15s}
.send:hover{filter:brightness(1.05);transform:translateY(-1px)}
.send:disabled{opacity:.45;cursor:wait}
.fine{text-align:center;color:var(--subtle);font-size:calc(10px * var(--ui-font-scale,1));margin:8px auto 0;max-width:850px}
.typing{color:var(--accent);letter-spacing:4px;font-size:calc(12px * var(--ui-font-scale,1));padding-top:4px;animation:pulse 1.1s infinite}
@keyframes pulse{50%{opacity:.35}}
.settings-backdrop{display:none;position:fixed;inset:0;background:#03060b88;z-index:19}
.settings-backdrop.open{display:block}
.settings{position:fixed;right:18px;top:82px;bottom:18px;width:min(370px,calc(100vw - 28px));background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:18px;z-index:20;box-shadow:var(--shadow);display:none;overflow:auto}
.settings.open{display:block;animation:appear .16s ease-out}
.settings-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:7px}
.settings-head b{font-size:calc(15px * var(--ui-font-scale,1))}
.settings-intro{font-size:calc(11px * var(--ui-font-scale,1));color:var(--muted);line-height:1.6;margin:0 0 17px}
.setting-group{border-top:1px solid var(--line);padding:15px 0}
.group-title{font-size:calc(10px * var(--ui-font-scale,1));letter-spacing:.12em;color:var(--subtle);font-weight:900;margin-bottom:12px}
.setting{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:12px 0;font-size:calc(12px * var(--ui-font-scale,1));color:var(--text)}
.setting span small{display:block;color:var(--muted);font-size:calc(10px * var(--ui-font-scale,1));margin-top:3px}
.setting input[type="number"]{width:84px}
.setting input[type="range"]{width:125px;accent-color:var(--accent)}
.setting select,.setting input[type="number"]{background:var(--input);border:1px solid var(--line);border-radius:8px;color:var(--text);padding:7px 8px;font-size:calc(11px * var(--ui-font-scale,1))}
.accent-options{display:flex;gap:8px}
.accent-choice{width:27px;height:27px;border-radius:50%;border:2px solid var(--line);padding:0}
.accent-choice[aria-pressed="true"]{outline:2px solid var(--text);outline-offset:2px}
.accent-choice[data-value="lime"]{background:#b9f36b}.accent-choice[data-value="blue"]{background:#80b9ff}.accent-choice[data-value="violet"]{background:#c5a4ff}.accent-choice[data-value="orange"]{background:#ffbd79}
.toast{position:fixed;left:50%;bottom:28px;transform:translate(-50%,20px);opacity:0;pointer-events:none;background:var(--panel2);border:1px solid var(--line);color:var(--text);padding:10px 14px;border-radius:10px;font-size:calc(11px * var(--ui-font-scale,1));z-index:30;box-shadow:var(--shadow);transition:.2s}
.toast.show{opacity:1;transform:translate(-50%,0)}
.memory-action{width:100%;border:1px solid var(--line);border-radius:9px;background:var(--panel2);color:var(--text);padding:9px 11px;font-size:calc(11px * var(--ui-font-scale,1));font-weight:750;text-align:left;margin:6px 0}.memory-action:hover{border-color:var(--accent)}.memory-action:disabled{opacity:.55;cursor:wait}.memory-search-row{display:flex;gap:6px;margin-top:8px}.memory-search-row input{min-width:0;flex:1;background:var(--input);border:1px solid var(--line);border-radius:8px;color:var(--text);padding:8px;font-size:calc(11px * var(--ui-font-scale,1))}.memory-results{display:grid;gap:7px;margin-top:9px}.memory-result{border:1px solid var(--line);border-radius:9px;background:var(--input);padding:9px;font-size:calc(10px * var(--ui-font-scale,1));line-height:1.5;overflow-wrap:anywhere}.memory-result small{display:block;color:var(--muted);margin-bottom:5px}.memory-result p{margin:0 0 7px;white-space:pre-wrap}.memory-result button{border:1px solid var(--line);border-radius:6px;background:transparent;color:var(--muted);padding:4px 7px;font-size:calc(9px * var(--ui-font-scale,1))}.memory-status{font-size:calc(10px * var(--ui-font-scale,1));color:var(--muted);line-height:1.5;margin:8px 0}.answer-strategy-note{margin-top:9px;color:var(--subtle);font-size:calc(10px * var(--ui-font-scale,1));line-height:1.45}
.answer-feedback{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-top:9px;color:var(--muted);font-size:calc(10px * var(--ui-font-scale,1))}
.answer-feedback button{border:1px solid var(--line);background:var(--panel2);color:var(--muted);padding:5px 9px;border-radius:7px;font-size:inherit;cursor:pointer}
.answer-feedback button:hover{border-color:var(--accent);color:var(--text)}
.answer-feedback button:disabled{opacity:.55;cursor:wait}
.answer-feedback-reason{max-width:120px;border:1px solid var(--line);border-radius:7px;background:var(--panel2);color:var(--text);padding:5px 7px;font-size:inherit}
.answer-review-item{margin-top:5px;padding-left:9px;border-left:2px solid var(--line);overflow-wrap:anywhere}
#answerOrchestrationReview strong{display:block;color:var(--text);font-size:calc(10px * var(--ui-font-scale,1))}
#answerOrchestrationReview .answer-review-subtitle{margin-top:8px;color:var(--muted)}
.memory-source-note{font-size:calc(10px * var(--ui-font-scale,1));line-height:1.5;color:var(--muted);margin:7px 0 0;padding:7px 9px;border:1px solid var(--line);border-radius:8px;background:var(--panel2);overflow-wrap:anywhere}.knowledge-save{display:inline-flex;align-items:center;gap:5px;margin:7px 6px 0 0;border:1px solid var(--line);border-radius:7px;background:var(--panel2);color:var(--text);padding:6px 9px;font-size:calc(10px * var(--ui-font-scale,1));font-weight:700;cursor:pointer}.knowledge-save:hover{border-color:var(--accent)}.knowledge-save:disabled{opacity:.55;cursor:wait}
.mobile-overlay{display:none}
.ai-status{width:min(var(--content-width),calc(100% - 36px));margin:14px auto 0;padding:14px 16px;border:1px solid color-mix(in srgb,var(--accent) 26%,var(--line));border-radius:16px;background:linear-gradient(115deg,color-mix(in srgb,var(--accent) 9%,var(--panel)),var(--panel) 62%);box-shadow:0 12px 36px #00000012;display:grid;grid-template-columns:42px minmax(0,1fr) auto;align-items:center;gap:13px;animation:status-in .24s ease-out}
@keyframes status-in{from{opacity:0;transform:translateY(-7px)}to{opacity:1;transform:translateY(0)}}
.ai-status[hidden]{display:none}
.status-orb{width:40px;height:40px;border-radius:13px;background:var(--panel2);border:1px solid color-mix(in srgb,var(--accent) 40%,var(--line));display:grid;place-items:center;position:relative;overflow:hidden}
.status-orb:before{content:"";position:absolute;inset:-30%;background:conic-gradient(from 0deg,transparent 0 52%,var(--accent) 75%,transparent 92%);animation:spin 2.3s linear infinite}
.status-orb:after{content:"S";position:absolute;inset:3px;border-radius:10px;background:var(--panel);display:grid;place-items:center;font-weight:950;font-size:calc(14px * var(--ui-font-scale,1));color:var(--accent)}
@keyframes spin{to{transform:rotate(360deg)}}
.status-copy{min-width:0}
.status-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.status-head strong{font-size:calc(12px * var(--ui-font-scale,1));letter-spacing:.01em}
.status-live{width:7px;height:7px;border-radius:50%;background:var(--accent);box-shadow:0 0 0 4px color-mix(in srgb,var(--accent) 15%,transparent);animation:live-pulse 1.5s ease-in-out infinite}
@keyframes live-pulse{50%{opacity:.35;transform:scale(.8)}}
.status-detail{font-size:calc(10px * var(--ui-font-scale,1));color:var(--muted);margin-top:5px;overflow-wrap:anywhere}
.status-metrics{display:flex;flex-wrap:wrap;gap:12px;margin-top:8px}
.status-metric{font-size:calc(9px * var(--ui-font-scale,1));color:var(--subtle)}
.status-metric b{color:var(--text);font-variant-numeric:tabular-nums;font-size:calc(10px * var(--ui-font-scale,1));margin-left:3px}
.status-metric-char{padding:5px 9px;border:1px solid color-mix(in srgb,var(--accent) 38%,var(--line));border-radius:10px;background:color-mix(in srgb,var(--accent) 10%,var(--panel));color:var(--accent);font-weight:850;letter-spacing:.02em}.status-metric-char b{color:var(--accent);font-size:calc(12px * var(--ui-font-scale,1));font-weight:950}
.status-bars{display:flex;gap:3px;align-items:center;height:13px;margin-left:auto}
.status-bars i{display:block;width:3px;height:5px;border-radius:5px;background:var(--accent);animation:equalize .8s ease-in-out infinite alternate}
.status-bars i:nth-child(2){animation-delay:.12s}.status-bars i:nth-child(3){animation-delay:.24s}.status-bars i:nth-child(4){animation-delay:.36s}.status-bars i:nth-child(5){animation-delay:.48s}
@keyframes equalize{to{height:13px;opacity:.5}}
.status-track{height:3px;background:var(--panel2);border-radius:4px;overflow:hidden;margin-top:10px}
.status-track span{display:block;height:100%;width:24%;border-radius:4px;background:var(--accent);transition:width .22s ease}
.status-track span.indeterminate{width:35%;animation:track-slide 1.3s ease-in-out infinite}
@keyframes track-slide{from{transform:translateX(-110%)}to{transform:translateX(320%)}}
.status-backend{font-size:calc(9px * var(--ui-font-scale,1));color:var(--accent);border:1px solid color-mix(in srgb,var(--accent) 35%,var(--line));border-radius:20px;padding:5px 8px;white-space:nowrap}
.stop{min-height:35px;border:1px solid #a94c55;background:#3a1e27;color:#ffd9dc;border-radius:10px;padding:0 12px;font-size:calc(11px * var(--ui-font-scale,1));font-weight:800;transition:.15s}
:root[data-theme="light"] .stop{background:#fff0f1;color:#a52d3b}
.stop:hover{background:#54232f;border-color:#ff7b86}
.stop:disabled{opacity:.5;cursor:wait}
@media(max-width:820px){.ai-status{width:calc(100% - 22px);grid-template-columns:35px minmax(0,1fr);gap:10px;padding:11px 12px;margin-top:10px}.status-orb{width:34px;height:34px}.status-backend{grid-column:2;justify-self:start}.status-metrics{gap:8px}.status-bars{display:none}}
@media(prefers-reduced-motion:reduce){.status-orb:before,.status-live,.status-bars i,.status-track span.indeterminate{animation:none!important}}
@media(max-width:820px){.app{grid-template-columns:1fr}.side{position:fixed;inset:0 auto 0 0;width:min(300px,88vw);transform:translateX(-105%);transition:transform .22s;box-shadow:15px 0 50px #0008}.side.open{transform:translateX(0)}.mobile{display:grid}.top{height:60px;flex-basis:60px;padding:0 13px}.top-left{gap:8px}.top-tools{gap:6px}.status-pill{display:none}.messages{width:100%;padding:24px 14px 38px;gap:21px}.composer-wrap{padding:9px 11px max(12px,env(safe-area-inset-bottom))}.welcome{padding:34px 17px 50px}.suggestions{grid-template-columns:1fr;max-width:480px}.settings{right:10px;top:68px;bottom:10px}.msg-tools{opacity:1}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;transition-duration:.01ms!important;scroll-behavior:auto!important}}

/* Expanded visual themes and accent palette */
:root[data-theme="midnight"]{color-scheme:dark;--bg:#090e1b;--side:#10182a;--panel:#151f34;--panel2:#1b2942;--line:#2a3b59;--text:#edf3ff;--muted:#a2b1ca;--subtle:#7485a3;--bubble:#162238;--input:#111b2e;--shadow:0 24px 70px #02061399}
:root[data-theme="graphite"]{color-scheme:dark;--bg:#17191d;--side:#1d2025;--panel:#252a31;--panel2:#2c323b;--line:#3d4652;--text:#f2f4f7;--muted:#b0bac7;--subtle:#818d9b;--bubble:#252a31;--input:#20252c}
:root[data-theme="ocean"]{color-scheme:dark;--bg:#071923;--side:#0b2230;--panel:#103040;--panel2:#163b4d;--line:#285366;--text:#e8f8ff;--muted:#a4c2d0;--subtle:#7698a8;--bubble:#113144;--input:#0c2635}
:root[data-theme="forest"]{color-scheme:dark;--bg:#101b17;--side:#17251e;--panel:#1e3027;--panel2:#263b30;--line:#3b5647;--text:#eef8f0;--muted:#b0c8b6;--subtle:#809d88;--bubble:#203329;--input:#182820}
:root[data-theme="sakura"]{color-scheme:dark;--bg:#21151f;--side:#2b1c2a;--panel:#382536;--panel2:#452d43;--line:#61415d;--text:#fff0f7;--muted:#d8b8ca;--subtle:#aa879e;--bubble:#392637;--input:#2e202d}

/* Community-inspired editor themes */
:root[data-theme="dracula"]{color-scheme:dark;--bg:#282a36;--side:#21222c;--panel:#343746;--panel2:#3b3e50;--line:#50546b;--text:#f8f8f2;--muted:#c6c6d1;--subtle:#9da0b5;--bubble:#343746;--input:#242631;--accent:#bd93f9;--accentText:#171321}
:root[data-theme="nord"]{color-scheme:dark;--bg:#2e3440;--side:#272d38;--panel:#3b4252;--panel2:#434c5e;--line:#4c566a;--text:#eceff4;--muted:#d8dee9;--subtle:#a3b1c6;--bubble:#343c4b;--input:#303744;--accent:#88c0d0;--accentText:#202b35}
:root[data-theme="catppuccin-mocha"]{color-scheme:dark;--bg:#1e1e2e;--side:#181825;--panel:#242438;--panel2:#313149;--line:#45475a;--text:#cdd6f4;--muted:#bac2de;--subtle:#9399b2;--bubble:#29293f;--input:#242438;--accent:#cba6f7;--accentText:#211b2b}
:root[data-theme="catppuccin-latte"]{color-scheme:light;--bg:#eff1f5;--side:#e6e9ef;--panel:#e6e9ef;--panel2:#dce0e8;--line:#ccd0da;--text:#4c4f69;--muted:#5c5f77;--subtle:#7c7f93;--bubble:#ffffff;--input:#f5f5f7;--accent:#8839ef;--accentText:#ffffff}
:root[data-theme="tokyo-night"]{color-scheme:dark;--bg:#1a1b26;--side:#16161e;--panel:#24283b;--panel2:#292e42;--line:#3b4261;--text:#c0caf5;--muted:#a9b1d6;--subtle:#7982a9;--bubble:#222638;--input:#1f2335;--accent:#7aa2f7;--accentText:#151827}
:root[data-theme="gruvbox-dark"]{color-scheme:dark;--bg:#282828;--side:#1d2021;--panel:#32302f;--panel2:#3c3836;--line:#504945;--text:#ebdbb2;--muted:#d5c4a1;--subtle:#a89984;--bubble:#32302f;--input:#292524;--accent:#fabd2f;--accentText:#282828}
:root[data-theme="gruvbox-light"]{color-scheme:light;--bg:#fbf1c7;--side:#f2e5bc;--panel:#f2e5bc;--panel2:#ebdbb2;--line:#d5c4a1;--text:#3c3836;--muted:#504945;--subtle:#7c6f64;--bubble:#fff8dc;--input:#f8edc3;--accent:#b57614;--accentText:#fff8dc}
:root[data-theme="solarized-dark"]{color-scheme:dark;--bg:#002b36;--side:#073642;--panel:#0b3b46;--panel2:#104651;--line:#28545d;--text:#fdf6e3;--muted:#eee8d5;--subtle:#93a1a1;--bubble:#073642;--input:#06313c;--accent:#268bd2;--accentText:#fdf6e3}
:root[data-theme="solarized-light"]{color-scheme:light;--bg:#fdf6e3;--side:#eee8d5;--panel:#f5efdc;--panel2:#eee8d5;--line:#d8d1bd;--text:#586e75;--muted:#657b83;--subtle:#839496;--bubble:#fffaf0;--input:#f8f1df;--accent:#268bd2;--accentText:#ffffff}
:root[data-theme="one-dark"]{color-scheme:dark;--bg:#282c34;--side:#21252b;--panel:#2c313a;--panel2:#333943;--line:#454c59;--text:#abb2bf;--muted:#9da5b4;--subtle:#777f8e;--bubble:#2c313a;--input:#252a31;--accent:#61afef;--accentText:#15202b}
:root[data-theme="monokai"]{color-scheme:dark;--bg:#272822;--side:#202117;--panel:#303127;--panel2:#3a3b30;--line:#515247;--text:#f8f8f2;--muted:#cfcfc2;--subtle:#a6a69a;--bubble:#303127;--input:#25261f;--accent:#a6e22e;--accentText:#202117}
:root[data-theme="github-dark"]{color-scheme:dark;--bg:#0d1117;--side:#010409;--panel:#161b22;--panel2:#21262d;--line:#30363d;--text:#e6edf3;--muted:#b1bac4;--subtle:#8b949e;--bubble:#161b22;--input:#0d1117;--accent:#2f81f7;--accentText:#ffffff}
:root[data-theme="github-light"]{color-scheme:light;--bg:#ffffff;--side:#f6f8fa;--panel:#ffffff;--panel2:#f6f8fa;--line:#d0d7de;--text:#1f2328;--muted:#59636e;--subtle:#6e7781;--bubble:#f6f8fa;--input:#ffffff;--accent:#0969da;--accentText:#ffffff}
:root[data-theme="rose-pine"]{color-scheme:dark;--bg:#191724;--side:#1f1d2e;--panel:#26233a;--panel2:#312e49;--line:#403d5b;--text:#e0def4;--muted:#c6c3df;--subtle:#908caa;--bubble:#26233a;--input:#1f1d2e;--accent:#ebbcba;--accentText:#2b2027}
:root[data-theme="everforest"]{color-scheme:dark;--bg:#2d353b;--side:#272e33;--panel:#343f44;--panel2:#3d484d;--line:#4b565c;--text:#d3c6aa;--muted:#c0b9a3;--subtle:#9da99b;--bubble:#343f44;--input:#2f393e;--accent:#a7c080;--accentText:#26302b}
:root[data-theme="kanagawa"]{color-scheme:dark;--bg:#1f1f28;--side:#16161d;--panel:#2a2a37;--panel2:#363646;--line:#49495a;--text:#dcd7ba;--muted:#c8c093;--subtle:#938aa9;--bubble:#2a2a37;--input:#22222d;--accent:#7e9cd8;--accentText:#171923}
:root[data-theme="ayu-dark"]{color-scheme:dark;--bg:#0b0e14;--side:#0f131a;--panel:#171b24;--panel2:#202632;--line:#303744;--text:#bfbdb6;--muted:#a6a69c;--subtle:#777e8b;--bubble:#171b24;--input:#11151d;--accent:#e6b450;--accentText:#242016}
:root[data-theme="high-contrast"]{color-scheme:dark;--bg:#000000;--side:#050505;--panel:#111111;--panel2:#1b1b1b;--line:#777777;--text:#ffffff;--muted:#e6e6e6;--subtle:#c2c2c2;--bubble:#111111;--input:#050505;--accent:#ffff00;--accentText:#000000}
:root[data-theme="catppuccin-latte"] .stop,
:root[data-theme="gruvbox-light"] .stop,
:root[data-theme="solarized-light"] .stop,
:root[data-theme="github-light"] .stop{background:#fff0f1;color:#a52d3b}
:root[data-accent="sky"]{--accent:#7dd3fc;--accentText:#08202b}
:root[data-accent="rose"]{--accent:#fb7185;--accentText:#300a12}
:root[data-accent="teal"]{--accent:#2dd4bf;--accentText:#06231f}
:root[data-accent="cyan"]{--accent:#22d3ee;--accentText:#06242a}
:root[data-accent="pink"]{--accent:#f472b6;--accentText:#300a22}
:root[data-accent="red"]{--accent:#f87171;--accentText:#300b0b}
:root[data-accent="amber"]{--accent:#fbbf24;--accentText:#2b1b03}
:root[data-accent="emerald"]{--accent:#34d399;--accentText:#06271c}
:root[data-accent="indigo"]{--accent:#818cf8;--accentText:#151638}
.accent-options{display:grid;grid-template-columns:repeat(6,29px);gap:12px 10px;align-items:center}
.accent-choice{width:27px;height:27px;box-shadow:0 2px 8px #0002;transition:transform .16s,border-color .16s}
.accent-choice:hover{transform:scale(1.14)}
.accent-choice[data-value="sky"]{background:#7dd3fc}.accent-choice[data-value="rose"]{background:#fb7185}
.accent-choice[data-value="teal"]{background:#2dd4bf}.accent-choice[data-value="cyan"]{background:#22d3ee}
.accent-choice[data-value="pink"]{background:#f472b6}.accent-choice[data-value="red"]{background:#f87171}
.accent-choice[data-value="amber"]{background:#fbbf24}.accent-choice[data-value="emerald"]{background:#34d399}
.accent-choice[data-value="indigo"]{background:#818cf8}
.theme-options select{min-width:125px}
.app{transition:grid-template-columns .3s cubic-bezier(.2,.8,.2,1)}
.app.sidebar-collapsed{--content-width:1280px}
.side{min-width:0;transition:opacity .2s ease,transform .3s cubic-bezier(.2,.8,.2,1),padding .3s ease,border-color .2s ease}
.app.sidebar-collapsed{grid-template-columns:0 minmax(0,1fr)}
.app.sidebar-collapsed .side{padding-left:0;padding-right:0;border-right:0;opacity:0;transform:translateX(-100%);pointer-events:none}
#menu{flex:0 0 auto}
.mobile-overlay{display:none}
@media(max-width:820px){
 .app,.app.sidebar-collapsed{grid-template-columns:1fr}
 .side.open{opacity:1;transform:translateX(0);pointer-events:auto}
 .mobile-overlay.open{display:block;position:fixed;inset:0;background:#03071199;backdrop-filter:blur(3px);z-index:7}
}
@media(prefers-reduced-motion:reduce){.app,.side,.accent-choice{transition:none!important;animation:none!important}}


/* Search results rendered as first-class, independent chat timeline entries */
.web-chat-msg{grid-template-columns:36px minmax(0,1fr);width:100%}
.web-chat-msg .avatar{background:color-mix(in srgb,var(--accent) 14%,var(--panel));border-color:color-mix(in srgb,var(--accent) 35%,var(--line));color:var(--accent);font-size:calc(18px * var(--ui-font-scale,1))}
.web-chat-body{min-width:0;padding:2px 0 0}
.web-chat-topline{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:11px}
.web-chat-label{color:var(--accent);font-size:calc(10px * var(--ui-font-scale,1));letter-spacing:.11em;font-weight:950}
.web-chat-count{border:1px solid var(--line);background:var(--panel);color:var(--muted);border-radius:20px;padding:4px 8px;font-size:calc(9px * var(--ui-font-scale,1))}
.web-chat-query{font-size:calc(15px * var(--ui-font-scale,1));font-weight:850;line-height:1.45;margin:0 0 5px;overflow-wrap:anywhere}
.web-chat-meta{color:var(--subtle);font-size:calc(10px * var(--ui-font-scale,1));margin:0 0 13px}
.web-chat-results{display:grid;gap:9px;min-width:0}
.web-chat-wiki-notice{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px;padding:13px 15px;border:1px solid color-mix(in srgb,var(--accent) 40%,var(--line));border-radius:12px;background:color-mix(in srgb,var(--accent) 8%,var(--panel))}
.web-chat-wiki-notice strong{font-size:calc(13px * var(--ui-font-scale,1));font-weight:850;color:var(--text)}
.web-chat-wiki-notice span{font-size:calc(10px * var(--ui-font-scale,1));font-weight:800;color:var(--accent)}
.web-chat-wiki-section{margin:3px 0 2px;color:var(--muted);font-size:calc(10px * var(--ui-font-scale,1));font-weight:850;letter-spacing:.1em;text-transform:uppercase}
.web-chat-image{display:block;width:min(100%,360px);max-height:220px;object-fit:contain;object-position:left center;margin:9px 0;border:1px solid var(--line);border-radius:10px;background:var(--panel2)}
.web-chat-result{min-width:0;padding:14px 16px;background:var(--panel);border:1px solid var(--line);border-radius:13px;transition:border-color .16s,background .16s,transform .16s}
.web-chat-result:hover{border-color:color-mix(in srgb,var(--accent) 44%,var(--line));background:var(--panel2);transform:translateY(-1px)}
.web-chat-source{display:flex;align-items:center;gap:8px;flex-wrap:wrap;color:var(--accent);font-size:calc(10px * var(--ui-font-scale,1));font-weight:800;margin-bottom:7px}
.web-chat-date{color:var(--subtle);font-size:calc(9px * var(--ui-font-scale,1));font-weight:500}
.web-chat-link{display:inline-block;padding:0;border:0;background:none;color:var(--text);font:inherit;font-size:calc(14px * var(--ui-font-scale,1));line-height:1.45;font-weight:850;text-align:left;text-decoration:none;overflow-wrap:anywhere;cursor:pointer}
.web-chat-link:hover{text-decoration:underline;text-decoration-color:var(--accent);text-underline-offset:3px}
.web-chat-snippet{color:var(--muted);font-size:calc(12px * var(--ui-font-scale,1));line-height:1.7;margin:7px 0 0;overflow-wrap:anywhere}
.web-chat-open{display:inline-flex;gap:5px;align-items:center;margin-top:9px;color:var(--subtle);font-size:calc(10px * var(--ui-font-scale,1));text-decoration:none}
.web-chat-open:hover{color:var(--accent)}
.web-chat-footer{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-top:11px;color:var(--subtle);font-size:calc(9px * var(--ui-font-scale,1))}
.web-chat-again{border:1px solid var(--line);background:var(--panel);color:var(--muted);border-radius:8px;padding:6px 9px;font-size:calc(10px * var(--ui-font-scale,1))}
.web-chat-again:hover{border-color:var(--accent);color:var(--text)}


.web-chat-read{display:inline-flex;align-items:center;gap:5px;margin:9px 0 0 10px;border:1px solid color-mix(in srgb,var(--accent) 35%,var(--line));background:color-mix(in srgb,var(--accent) 8%,var(--panel));color:var(--accent);border-radius:8px;padding:6px 9px;font-size:calc(10px * var(--ui-font-scale,1));font-weight:800}
.web-chat-read:hover{background:color-mix(in srgb,var(--accent) 17%,var(--panel))}
.web-chat-read:disabled{opacity:.55;cursor:wait}
.web-page-msg .avatar{background:color-mix(in srgb,var(--accent) 14%,var(--panel));color:var(--accent)}
.web-page-body{min-width:0;padding:2px 0 0}
.web-page-content{max-height:54vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:15px 17px;color:var(--muted);font-size:calc(12px * var(--ui-font-scale,1));line-height:1.75;scrollbar-gutter:stable}
.web-original-button{display:inline-flex;align-items:center;margin-top:11px;border:1px solid color-mix(in srgb,var(--accent) 40%,var(--line));border-radius:9px;padding:9px 12px;background:color-mix(in srgb,var(--accent) 9%,var(--panel));color:var(--accent);font-size:calc(11px * var(--ui-font-scale,1));font-weight:800}
.web-original-button:hover{background:color-mix(in srgb,var(--accent) 17%,var(--panel))}
.web-original-button:disabled{opacity:.55;cursor:wait}
.web-original-content{max-width:100%;max-height:75vh;overflow:auto;margin-top:12px;padding:16px;border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--text);font-size:calc(13px * var(--ui-font-scale,1));line-height:1.7;overflow-wrap:anywhere}
.web-original-content img,.web-original-content video,.web-original-content audio{max-width:100%;height:auto}
.web-original-content a{color:var(--accent);overflow-wrap:anywhere}
.web-live-frame{display:block;width:100%;min-height:70vh;margin-top:10px;border:1px solid var(--line);border-radius:12px;background:#fff}
.web-original-content table{width:max-content;min-width:100%;border-collapse:collapse;font-size:.92em}
.web-original-content th,.web-original-content td{padding:7px 10px;border:1px solid var(--line);vertical-align:top}
.web-original-content th{background:var(--panel2)}
.web-original-table{max-width:100%;overflow:auto;margin:12px 0;border:1px solid var(--line);border-radius:9px}
.web-original-error{color:#e3a45b;font-size:calc(12px * var(--ui-font-scale,1))}
.web-page-link{color:var(--accent);font-size:calc(10px * var(--ui-font-scale,1));text-decoration:none;overflow-wrap:anywhere}
.web-page-link:hover{text-decoration:underline}

/* Search media is rendered inline in the native chat timeline. */
.media-grid{display:grid;gap:10px;min-width:0}
.media-grid.image{grid-template-columns:repeat(auto-fill,minmax(145px,1fr))}
.media-grid.video,.media-grid.audio{grid-template-columns:repeat(auto-fill,minmax(min(100%,265px),1fr))}
.media-card{min-width:0;overflow:hidden;border:1px solid var(--line);border-radius:13px;background:var(--panel)}
.media-thumb-link{display:block;overflow:hidden;background:var(--panel2);aspect-ratio:4/3}
.media-thumb{display:block;width:100%;height:100%;object-fit:cover}
.media-video-preview{position:relative;aspect-ratio:16/9;overflow:hidden;background:#080b10}
.media-video-preview .media-thumb{width:100%;height:100%;object-fit:cover}
.media-play{position:absolute;inset:50% auto auto 50%;transform:translate(-50%,-50%);display:grid;place-items:center;width:52px;height:52px;border:1px solid #ffffff88;border-radius:50%;background:#090d17cc;color:#fff;font-size:calc(20px * var(--ui-font-scale,1));box-shadow:0 5px 20px #0008}
.media-play:hover{background:var(--accent);color:var(--accentText)}
.media-player{display:block;width:100%;aspect-ratio:16/9;border:0;background:#080b10}
.media-info{padding:10px 11px}
.media-title{display:block;color:var(--text);font-size:calc(11px * var(--ui-font-scale,1));line-height:1.5;font-weight:800;text-decoration:none;overflow-wrap:anywhere}
.media-title:hover{color:var(--accent)}
.media-source{margin-top:5px;color:var(--subtle);font-size:calc(9px * var(--ui-font-scale,1));overflow-wrap:anywhere}
.media-open{display:inline-block;margin-top:7px;color:var(--accent);font-size:calc(9px * var(--ui-font-scale,1));font-weight:800;text-decoration:none}
.media-open:hover{text-decoration:underline}
.media-snippet{margin:6px 0 0;color:var(--muted);font-size:calc(10px * var(--ui-font-scale,1));line-height:1.55}
.media-next,.media-download{display:inline-flex;align-items:center;justify-content:center;gap:7px;margin-top:12px;border:1px solid var(--line);border-radius:9px;padding:9px 12px;background:var(--panel);color:var(--text);font-size:calc(10px * var(--ui-font-scale,1));font-weight:850;text-decoration:none}
.media-next:hover,.media-download:hover{border-color:var(--accent);color:var(--accent)}
.media-next:disabled{opacity:.55;cursor:wait}
.search-pagination{display:flex;align-items:center;justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-top:12px}
.search-page-button{border:1px solid var(--line);border-radius:9px;padding:8px 12px;background:var(--panel);color:var(--text);font-size:calc(10px * var(--ui-font-scale,1));font-weight:850}
.search-page-button:hover:not(:disabled){border-color:var(--accent);color:var(--accent)}
.search-page-button:disabled{opacity:.42;cursor:not-allowed}
.search-page-status{color:var(--subtle);font-size:calc(10px * var(--ui-font-scale,1));font-weight:750;padding:0 4px}
.media-download{border-color:color-mix(in srgb,var(--accent) 38%,var(--line));background:color-mix(in srgb,var(--accent) 8%,var(--panel));color:var(--accent)}
.media-archive-meta{margin-top:7px;color:var(--subtle);font-size:calc(9px * var(--ui-font-scale,1));line-height:1.5}

</style>
</head>
<body>
<div class="app" id="app">
 <aside class="side" id="side">
  <div class="brand"><div class="logo">S</div><div><div class="brand-name">SIFO AI</div><span class="brand-sub">Native Intelligence</span></div></div>
  <button class="new" id="new" type="button"><span class="new-icon">＋</span><span>New chat</span></button>
  <div class="search-wrap"><span>⌕</span><input class="search" id="search" type="search" placeholder="Search conversations..." aria-label="Search conversations"></div>
  <div class="section-head"><span class="label">CONVERSATIONS</span><span class="count" id="chatCount">0</span></div>
  <div class="tabs"><button class="tab active" id="activeTab" type="button">Active</button><button class="tab" id="hiddenTab" type="button">Hidden</button></div>
  <div class="history" id="history"></div>
  <div class="side-bottom">
   <div class="local-note"><i class="dot"></i><span>Chats are stored locally. Hiding a chat does not delete its contents.</span></div>
   <button class="backup" id="export">⇩　Export chat backup</button>
  </div>
 </aside>
 <div class="mobile-overlay" id="mobileOverlay" aria-hidden="true"></div>
 <main class="main">
  <header class="top">
   <div class="top-left">
    <button class="icon" id="menu" type="button" title="Toggle sidebar" aria-label="Toggle sidebar" aria-expanded="true">☰</button>
    <div style="min-width:0"><div class="top-title" id="topTitle">SIFO Assistant</div><span class="top-sub">OLMo 3 · Stage 4 Instruct · Vulkan-required native runtime · No Ollama daemon</span></div>
    <span class="status-pill">LOCAL AI</span>
   </div>
   <div class="top-tools"><button class="icon" id="settingsBtn" type="button" title="Display and model settings" aria-label="Settings">⚙</button></div>
  </header>
  <div class="ai-status" id="aiStatus" hidden aria-live="polite" aria-atomic="true">
   <div class="status-orb" aria-hidden="true"></div>
   <div class="status-copy">
    <div class="status-head"><span class="status-live" id="statusLive"></span><strong id="activityTitle">Starting AI</strong><span class="status-bars" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span></div>
    <div class="status-detail" id="activityDetail">Connecting to the local runtime…</div>
    <div class="status-metrics">
     <span class="status-metric">Elapsed<b id="metricElapsed">0.0 s</b></span>
     <span class="status-metric">Prompt<b id="metricPrompt">0 / 0</b></span>
     <span class="status-metric">Generated tokens<b id="metricGenerated">0</b></span>
     <span class="status-metric status-metric-char" title="Visible grapheme clusters, including spaces and punctuation">✦ Characters<b id="metricGeneratedChars">0</b></span>
     <span class="status-metric">Model<b id="metricModel">OLMo 3 1B</b></span>
    </div>
    <div class="status-track"><span class="indeterminate" id="statusProgress"></span></div>
   </div>
   <span class="status-backend" id="backendLabel">Vulkan · LOCAL</span>
  </div>
  <section class="content" id="content">
   <div class="welcome" id="welcome">
    <div class="orb">S</div>
    <h1>How can SIFO help you today?</h1>
    <p>Your local AI assistant. Start a conversation, explore ideas, or solve problems with SIFO.</p>
    <div class="suggestions">
     <button class="suggestion" data-prompt="Explain SQLite with a simple example."><strong>Learn something</strong>Understand a technical concept in simple terms</button>
     <button class="suggestion" data-prompt="Help me debug the following Python code:"><strong>Code and debug</strong>Work through a programming problem step by step</button>
     <button class="suggestion" data-prompt="Create a practical, step-by-step Linux learning plan."><strong>Make a plan</strong>Turn a goal into clear, actionable steps</button>
     <button class="suggestion" data-prompt="Summarize the key ideas behind local AI inference."><strong>Explore ideas</strong>Learn about AI and local technology</button>
    </div>
   </div>
   <div class="messages" id="messages" hidden></div>
  </section>
  <div class="composer-wrap">
   <form class="composer" id="form">
    <div class="attach-toolbar">
    <button class="attach-button" id="attachButton" type="button">＋　Attach files</button>
    <input id="fileInput" type="file" multiple hidden accept=".pdf,.docx,.odt,.rtf,.txt,.md,.markdown,.csv,.tsv,.xlsx,.pptx,.json,.jsonl,.xml,.yaml,.yml,.toml,.ini,.cfg,.log,.py,.pyw,.js,.jsx,.ts,.tsx,.html,.htm,.css,.sql,.sh,.bash,.c,.h,.cpp,.hpp,.rs,.go,.java,.kt,.swift,.rb,.php,.png,.jpg,.jpeg,.webp,.gif,.mp3,.wav,.flac,.m4a,.ogg,.mp4,.mkv,.webm,.mov">
    <span class="attach-hint" id="attachHint">PDF, documents, images, audio and video · no fixed file-size cap</span>
   </div>
   <div class="attachment-tray" id="pendingFiles" hidden></div>
   <textarea id="prompt" rows="1" placeholder="Message SIFO or search the web, images, and videos..." aria-label="Message SIFO"></textarea>
    <div class="compose-foot"><span class="hint" id="composerHint">Enter to send · Shift + Enter for a new line</span><button class="stop" id="stop" type="button" hidden>■　Stop</button><button class="send" id="send" type="submit" aria-label="Send message">↑</button></div>
   </form>
   <div class="fine">SIFO can make mistakes. Verify important information.</div>
  </div>
 </main>
</div>
<div class="settings-backdrop" id="settingsBackdrop"></div>
<aside class="settings" id="settings" aria-label="SIFO settings">
 <div class="settings-head"><b>SIFO Settings</b><button class="icon" id="closeSettings" type="button" aria-label="Close settings">×</button></div>
 <p class="settings-intro">Customize the chat appearance and generation parameters. These preferences are saved in this browser.</p>
 <div class="setting-group">
  <div class="group-title">APPEARANCE</div>
  <label class="setting"><span>Theme<small>Choose a complete color palette</small></span><select id="theme">
   <optgroup label="SIFO classics">
    <option value="midnight">Midnight</option><option value="dark">Classic dark</option><option value="graphite">Graphite</option><option value="ocean">Ocean</option><option value="forest">Forest</option><option value="sakura">Sakura</option><option value="light">Light</option><option value="system">Follow system</option>
   </optgroup>
   <optgroup label="Popular editor themes">
    <option value="dracula">Dracula</option><option value="nord">Nord</option><option value="one-dark">One Dark</option><option value="monokai">Monokai</option><option value="github-dark">GitHub Dark</option><option value="github-light">GitHub Light</option>
   </optgroup>
   <optgroup label="Pastel & nature">
    <option value="catppuccin-mocha">Catppuccin Mocha</option><option value="catppuccin-latte">Catppuccin Latte</option><option value="rose-pine">Rosé Pine</option><option value="everforest">Everforest</option>
   </optgroup>
   <optgroup label="Night, retro & classic palettes">
    <option value="tokyo-night">Tokyo Night</option><option value="gruvbox-dark">Gruvbox Dark</option><option value="gruvbox-light">Gruvbox Light</option><option value="solarized-dark">Solarized Dark</option><option value="solarized-light">Solarized Light</option><option value="kanagawa">Kanagawa</option><option value="ayu-dark">Ayu Dark</option><option value="high-contrast">High Contrast Black</option>
   </optgroup>
  </select></label>
  <div class="setting"><span>Accent color<small>Choose from thirteen UI highlight colors</small></span><div class="accent-options"><button class="accent-choice" type="button" data-value="lime" title="Lime" aria-label="Lime" aria-pressed="true"></button><button class="accent-choice" type="button" data-value="blue" title="Blue" aria-label="Blue" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="violet" title="Violet" aria-label="Violet" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="orange" title="Orange" aria-label="Orange" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="sky" title="Sky" aria-label="Sky" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="rose" title="Rose" aria-label="Rose" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="teal" title="Teal" aria-label="Teal" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="cyan" title="Cyan" aria-label="Cyan" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="pink" title="Pink" aria-label="Pink" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="red" title="Red" aria-label="Red" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="amber" title="Amber" aria-label="Amber" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="emerald" title="Emerald" aria-label="Emerald" aria-pressed="false"></button><button class="accent-choice" type="button" data-value="indigo" title="Indigo" aria-label="Indigo" aria-pressed="false"></button></div></div>
  <label class="setting"><span>Font family<small id="fontStatus">Loading fonts from GNU/Linux fontconfig…</small></span><select id="font"><option value="system">System default (GNU/Linux)</option><option value="serif">Generic serif</option><option value="mono">Generic monospace</option></select></label>
  <label class="setting"><span>Font size <small id="fontValue">15 px</small></span><input id="fontSize" type="range" min="13" max="48" step="1" value="15"></label>
 </div>
 <div class="setting-group">
  <div class="group-title">AI GENERATION</div>
  <label class="setting"><span>Temperature</span><input id="temp" type="number" min="0" max="2" step=".1" value="0"></label>
  <label class="setting"><span>Repeat penalty</span><input id="repeatPenalty" type="number" min="1" max="2" step=".01" value="1.15"></label>
  <label class="setting"><span>Request context tokens<small>Request limit; model architecture capacity remains unchanged</small></span><input id="contextTokens" type="number" min="1" max="32768" step="128" value="4096"></label>
  <label class="setting"><span>Maximum new tokens</span><input id="tokens" type="number" min="1" max="1024" step="16" value="512"></label>
  <label class="setting"><span>Top-p</span><input id="topP" type="number" min=".01" max="1" step=".05" value=".95"></label>
 </div>
 <div class="setting-group">
   <div class="group-title">CONTINUOUS LEARNING & KNOWLEDGE MEMORY</div>
   <p class="settings-intro">Only items you save manually or explicitly opt into auto-saving enter local SQLite memory. New sources remain unverified until you review them. This does not retrain model weights.</p>
   <label class="setting"><span>Use saved knowledge in answers<small>Retrieve matching approved notes before local inference</small></span><input id="memoryEnabled" type="checkbox" checked></label>
   <label class="setting"><span>Use reviewed knowledge only<small>Do not feed unreviewed chat or document text into the model</small></span><input id="memoryReviewedOnly" type="checkbox" checked></label>
   <label class="setting"><span>Auto-save completed AI chats<small>Opt in to add chat text to the unreviewed queue. Off by default.</small></span><input id="autoSaveChats" type="checkbox"></label>
   <label class="setting"><span>Auto-save web, Wikipedia and media search results<small>Save titles, URLs and short descriptions only. Video/audio content is not downloaded or transcribed. Off by default.</small></span><input id="autoSaveSearchSources" type="checkbox"></label>
   <div class="memory-status" id="memoryStats" aria-live="polite">Checking local knowledge memory…</div>
   <label class="setting"><span>Include extracted attachment text<small>Only readable text is saved; original media is not interpreted automatically</small></span><input id="includeMemoryAttachments" type="checkbox"></label>
   <button class="memory-action" id="rememberChat" type="button">＋ Save this conversation to shared memory</button>
   <div class="memory-search-row"><input id="memoryQuery" type="search" maxlength="300" placeholder="Search saved knowledge"><button class="memory-action" id="memorySearchButton" type="button" style="width:auto">Search</button></div>
   <div class="memory-results" id="memoryResults" aria-live="polite"></div>
  </div>
  <div class="setting-group">
   <div class="group-title">ANSWER ORCHESTRATION & RESEARCH</div>
   <p class="settings-intro">SIFO plans each answer from the Git-versioned strategy catalogue, searches local memory first, and uses a bounded web lookup only when the evidence policy identifies a gap.</p>
   <label class="setting"><span>Automatic web research when evidence is insufficient<small>Current facts and weak local evidence can trigger one bounded public search. Code and diagnostics remain local by default.</small></span><input id="autoWebSearch" type="checkbox" checked></label>
   <div class="memory-status" id="answerOrchestrationStats" aria-live="polite">Checking answer strategy catalogue…</div>
   <div class="memory-status" id="answerOrchestrationReview" aria-live="polite">Checking review signals…</div>
  </div>
  <div class="setting-group"><div class="group-title">PRIVACY & DATA</div><p class="settings-intro">Auto-capture is off until enabled. Each captured source is unverified; the default reviewed-only retrieval excludes it until you review it. You can disable capture, disable retrieval, or delete individual records above.</p></div>
</aside>
<div class="toast" id="toast" role="status" aria-live="polite"></div>
<script>
(()=> {
 const MODEL="sifo/olmo3:stage4",CHAT_KEY="sifo-webchat-v1",PREF_KEY="sifo-webchat-prefs-v1",ACTIVE_CHAT_KEY="sifo-webchat-active-v1";
 const $=id=>document.getElementById(id);
 let chats=[],active=null,busy=false,showHidden=false,toastTimer=null,pendingFiles=[];
 let activeRequestId=null,requestController=null,statusPoller=null,statusHideTimer=null,requestStartedAt=0,stopRequested=false,stopAccepted=false,busyLabel="SIFO",liveGeneratedText="",activeRequestConversationId=null,activityConversationId=null,queuedSends=0,sendQueue=Promise.resolve();
 let runtimeDispatchStartedAt=0,runtimeStatusAcknowledged=false,runtimeStartupTimedOut=false,statusPollInFlight=false;
 const RUNTIME_STATUS_ACK_TIMEOUT_MS=15000;
 const defaults={theme:"midnight",accent:"lime",font:"system",fontSize:15,temperature:0,repeatPenalty:1.15,contextTokens:4096,generationProfileVersion:3,topP:.95,tokens:512,sidebarCollapsed:false,memoryEnabled:false,memoryReviewedOnly:true,autoSaveChats:false,autoSaveSearchSources:false,autoWebSearch:false};
 let prefs={...defaults};
 const id=()=>Date.now().toString(36)+Math.random().toString(36).slice(2,7);
 function notify(message){const el=$("toast");el.textContent=message;el.classList.add("show");clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.classList.remove("show"),2400)}
 function save(){try{localStorage.setItem(CHAT_KEY,JSON.stringify(chats));localStorage.setItem(ACTIVE_CHAT_KEY,active||"");return true}catch(e){notify("Browser storage is full. Export a chat backup.");return false}}
 function savePrefs(){try{localStorage.setItem(PREF_KEY,JSON.stringify(prefs))}catch{}}
 function current(){return chats.find(c=>c.id===active)}
 function esc(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
  function md(source,context=null){
   let lines=String(source??"").replace(/\r\n?/g,"\n").split("\n");
   const tick=String.fromCharCode(96);
   const fencePattern=new RegExp("^ {0,3}("+tick+"{3,}|~{3,})(.*)$");
   const fenceAt=line=>{
    const match=String(line).match(fencePattern);
    if(!match||(match[1][0]===tick&&match[2].includes(tick)))return null;
    return {char:match[1][0],length:match[1].length,info:match[2]};
   };
   const visibleLines=()=>{
    const visible=[];let active=null;
    for(const line of lines){
     const marker=fenceAt(line);
     if(active){
      const close=marker&&marker.char===active.char&&marker.length>=active.length&&!marker.info.trim();
      visible.push("");if(close)active=null;continue;
     }
     if(marker){active={char:marker.char,length:marker.length};visible.push("");continue}
     visible.push(line);
    }
    return visible;
   };
   const visible=visibleLines();
   const headingMatch=line=>String(line).match(/^ {0,3}(#{1,6})[ \t]+(.+?)\s*#*\s*$/);
   const navOpenPattern=/^ {0,3}<nav\s+align\s*=\s*(["'])right\1\s*>$/i;
   const closeNavIndex=(startIndex)=>{
    let active=null;
    for(let index=startIndex+1;index<lines.length;index++){
     const marker=fenceAt(lines[index]);
     if(active){
      if(marker&&marker.char===active.char&&marker.length>=active.length&&!marker.info.trim())active=null;
      continue;
     }
     if(marker){active={char:marker.char,length:marker.length};continue}
     if(/^ {0,3}<\/nav>\s*$/i.test(lines[index]))return index;
    }
    return -1;
   };
   const tableCells=line=>{
    let value=String(line).trim();
    if(value.startsWith("|"))value=value.slice(1);
    if(value.endsWith("|")&&!value.endsWith("\\|"))value=value.slice(0,-1);
    const cells=[];let current="",escaped=false;
    for(const char of value){
     if(char==="|"&&!escaped){cells.push(current.trim());current="";continue}
     current+=char;
     if(char==="\\"&&!escaped)escaped=true;else escaped=false;
    }
    cells.push(current.trim());return cells;
   };
   const tableBlocks=rows=>{
    const blocks=[];
    for(let index=0;index+2<rows.length;index++){
     const header=rows[index].trim(),separator=rows[index+1].trim(),data=rows[index+2].trim();
     if(!header.includes("|")||!data.includes("|"))continue;
     const heads=tableCells(header),rules=tableCells(separator),first=tableCells(data);
     if(heads.length>=2&&heads.length===rules.length&&heads.length===first.length&&
        rules.every(cell=>/^:?-{3,}:?$/.test(cell))){
      blocks.push({index,columns:heads.length});
      index+=2;
      while(index+1<rows.length&&rows[index+1].includes("|")&&rows[index+1].trim())index++;
     }
    }
    return blocks;
   };

   const navBlocks=[];let navScanFence=null;
   for(let index=0;index<visible.length;index++){
    const marker=fenceAt(lines[index]);
    if(marker){
     if(!navScanFence)navScanFence={char:marker.char,length:marker.length};
     else if(marker.char===navScanFence.char&&marker.length>=navScanFence.length&&!marker.info.trim())navScanFence=null;
     continue;
    }
    if(navScanFence||!navOpenPattern.test(visible[index]))continue;
    const close=closeNavIndex(index);
    const firstSection=visible.findIndex((candidate,candidateIndex)=>
     candidateIndex>index&&headingMatch(candidate)?.[1].length===2
    );
    let boundary,closed=false,strayClose=null;
    if(close>index&&(firstSection<0||close<firstSection)){
     boundary=close;closed=true;
    }else if(firstSection>=0){
     boundary=firstSection;
     if(close>=firstSection)strayClose=close;
    }else{
     boundary=visible.length;
     if(close>=0)strayClose=close;
    }
    const blockEnd=closed?close:boundary-1;
    navBlocks.push({
     start:index,end:blockEnd,boundary,closed,strayClose,
     body:visible.slice(index+1,boundary)
    });
    index=blockEnd;
   }
   const navInterior=new Set();
   for(const block of navBlocks){
    for(let index=block.start;index<=block.end;index++)navInterior.add(index);
    if(block.strayClose!==null)navInterior.add(block.strayClose);
   }

   const headings=[],usedSlugs=new Set();
   for(let index=0;index<visible.length;index++){
    if(navInterior.has(index))continue;
    const heading=headingMatch(visible[index]);if(!heading)continue;
    const level=heading[1].length,title=heading[2].trim();
    const base=title.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}_ -]/gu,"").trim().replace(/\s+/g,"-")||"section";
    let slug=base,suffix=1;
    while(usedSlugs.has(slug)){slug=base+"-"+suffix++}
    usedSlugs.add(slug);
    headings.push({level,title,slug,lineIndex:index});
   }
   const h1=headings.filter(item=>item.level===1);
   const h2=headings.filter(item=>item.level===2);
   const firstH2=h2.length?h2[0].lineIndex:-1;
   const articleLines=visible.map((line,index)=>navInterior.has(index)?"":line);
   const articleTables=tableBlocks(articleLines);
   const factsTable=articleTables.find(item=>
    item.columns===2&&item.index>(h1[0]?.lineIndex??-1)&&(firstH2<0||item.index<firstH2)
   );
   const lastH2=h2.length?h2[h2.length-1].title:"";
   const hasSourcesHeading=/(?:sources?|references?|sumber|referensi)/i.test(lastH2);
   const hasLimitHeading=/(?:limitations?|information gaps?|caveats?|batasan|keterbatasan)/i.test(lastH2);
   const intent=String(context?.intent||context?.answer_intent||"").toLowerCase();
   const minimumH2=intent==="person"?5:4;
   const firstNonempty=visible.findIndex(line=>line.trim());
   const isWikiProArticle=h1.length===1&&h1[0].lineIndex===firstNonempty&&
    factsTable!==undefined&&firstH2>factsTable.index&&h2.length>=minimumH2&&
    hasSourcesHeading&&hasLimitHeading;
   const expectedH2Slugs=h2.map(item=>item.slug);
   const navIsValid=navBlocks.length===1&&navBlocks[0].closed&&navBlocks[0].strayClose===null&&
    navBlocks[0].start<firstH2&&
    tableBlocks(navBlocks[0].body).some(item=>item.columns===2)&&
    [...navBlocks[0].body.join("\n").matchAll(/\]\(#([^\s)]+)\)/g)]
     .map(match=>match[1]).join("\n")===expectedH2Slugs.join("\n");

   if(isWikiProArticle&&!navIsValid){
    const remove=new Set();
    for(const block of navBlocks){
     for(let index=block.start;index<=block.end;index++)remove.add(index);
     if(block.strayClose!==null)remove.add(block.strayClose);
    }
    const kept=lines.filter((_,index)=>!remove.has(index));
    const keptVisible=visible.filter((_,index)=>!remove.has(index));
    const keptHeadings=[],used=new Set();
    for(let index=0;index<keptVisible.length;index++){
     const heading=headingMatch(keptVisible[index]);if(!heading)continue;
     const title=heading[2].trim(),base=title.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}_ -]/gu,"").trim().replace(/\s+/g,"-")||"section";
     let slug=base,suffix=1;while(used.has(slug)){slug=base+"-"+suffix++}used.add(slug);
     keptHeadings.push({level:heading[1].length,title,slug,index});
    }
    const firstSection=keptHeadings.find(item=>item.level===2);
    if(firstSection){
     const rows=keptHeadings.filter(item=>item.level===2).map((item,index)=>
      "| "+String(index+1).padStart(2,"0")+" | ["+item.title.replaceAll("|","—").replaceAll("]","—")+"](#"+item.slug+") |"
     );
     const nav=['<nav align="right">',"","| Contents | Section |","|---|---|",...rows,"","</nav>",""];
     kept.splice(firstSection.index,0,...nav);
     lines=kept;
    }
   }

   const output=[];
   let paragraph=[],list=null,codeLines=null,activeFence=null;
   const inline=value=>{
    let text=esc(value);
    const code=[];
    const codePattern=new RegExp(tick+"([^"+tick+"]+)"+tick,"g");
    text=text.replace(codePattern,(_,item)=>{code.push("<code>"+item+"</code>");return "%%INLINECODE"+(code.length-1)+"%%"});
    text=text.replace(/\[([^\]]+)\]\(#([\p{L}\p{N}_-]+)\)/gu,(_,label,anchor)=>'<a href="#'+anchor+'">'+label+"</a>");
    text=text.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,(_,label,url)=>'<a href="'+url+'" target="_blank" rel="noopener noreferrer">'+label+"</a>");
    text=text.replace(/\*\*(.+?)\*\*/g,"<strong>$1</strong>");
    text=text.replace(/(^|[^\w])\*([^*\n]+)\*(?!\*)/g,"$1<em>$2</em>");
    return text.replace(/%%INLINECODE(\d+)%%/g,(_,index)=>code[Number(index)]||"");
   };
   const flushParagraph=()=>{if(!paragraph.length)return;output.push("<p>"+paragraph.map(inline).join("<br>")+"</p>");paragraph=[]};
   const flushList=()=>{if(!list)return;output.push("<"+list.tag+">"+list.items.map(item=>"<li>"+item+"</li>").join("")+"</"+list.tag+">");list=null};
   const flushAll=()=>{flushParagraph();flushList()};
   const headingIds=new Set();
   const closingFence=line=>{
    const marker=fenceAt(line);
    return activeFence&&marker&&marker.char===activeFence.char&&marker.length>=activeFence.length&&!marker.info.trim();
   };
   for(let index=0;index<lines.length;index++){
    const line=lines[index],marker=fenceAt(line);
    if(codeLines!==null){
     if(closingFence(line)){output.push("<pre><code>"+esc(codeLines.join("\n"))+"</code></pre>");codeLines=null;activeFence=null}
     else codeLines.push(line);
     continue;
    }
    if(marker){flushAll();codeLines=[];activeFence={char:marker.char,length:marker.length};continue}
    if(!line.trim()){flushAll();continue}
    if(navOpenPattern.test(line)){
     const block=navBlocks.find(item=>item.start===index);
     const navEnd=isWikiProArticle?closeNavIndex(index):(block&&block.closed&&block.strayClose===null?block.end:-1);
     if(navEnd>index){
      flushAll();
      const navBody=lines.slice(index+1,navEnd).join("\n");
      output.push('<nav class="wikipro-toc" aria-label="Table of contents">'+md(navBody,null)+'</nav>');
      index=navEnd;continue;
     }
    }
    const heading=headingMatch(line);
    if(heading){
     flushAll();const level=heading[1].length,title=heading[2].trim();
     const base=title.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}_ -]/gu,"").trim().replace(/\s+/g,"-")||"section";
     let slug=base,suffix=1;while(headingIds.has(slug)){slug=base+"-"+suffix++}headingIds.add(slug);
     const anchor=level===2?' id="'+esc(slug)+'"':"";
     output.push("<h"+level+anchor+">"+inline(title)+"</h"+level+">");continue;
    }
    if(line.includes("|")&&index+1<lines.length&&/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[index+1])){
     flushAll();const heads=tableCells(line),rows=[];index+=2;
     while(index<lines.length&&lines[index].includes("|")&&lines[index].trim()){rows.push(tableCells(lines[index]));index++}
     index--;
     output.push("<div class=\"markdown-table-wrap\"><table><thead><tr>"+
      heads.map(cell=>"<th>"+inline(cell)+"</th>").join("")+
      "</tr></thead><tbody>"+
      rows.map(row=>"<tr>"+heads.map((_,cellIndex)=>"<td>"+inline(row[cellIndex]||"")+"</td>").join("")+"</tr>").join("")+
      "</tbody></table></div>");continue;
    }
    if(/^(?:-{3,}|_{3,}|\*{3,})\s*$/.test(line.trim())){flushAll();output.push("<hr>");continue}
    if(/^>\s?/.test(line)){flushAll();const quote=[];while(index<lines.length&&/^>\s?/.test(lines[index])){quote.push(lines[index].replace(/^>\s?/,""));index++}index--;output.push("<blockquote><p>"+quote.map(inline).join("<br>")+"</p></blockquote>");continue}
    const item=line.match(/^\s*(?:([-+*])|(\d+[.)]))\s+(.+)$/);
    if(item){flushParagraph();const tag=item[2]?"ol":"ul";if(list&&list.tag!==tag)flushList();if(!list)list={tag,items:[]};list.items.push(inline(item[3]));continue}
    flushList();paragraph.push(line);
   }
   flushAll();
   if(codeLines!==null)output.push("<pre><code>"+esc(codeLines.join("\n"))+"</code></pre>");
   return output.join("\n");
  }
 function title(c){let m=(c.messages||[]).find(x=>x.role==="user");if(!m){const search=(c.messages||[]).find(x=>x.role==="web_search"&&x.search);if(search)return "Web: "+String(search.search.query||"Search").slice(0,32);return "New conversation"}let t=m.content.replace(/\s+/g," ").trim();return t.slice(0,42)+(t.length>42?"…":"")}
 function scrollToLatest(){const panel=$("content");requestAnimationFrame(()=>{panel.scrollTop=panel.scrollHeight;requestAnimationFrame(()=>{panel.scrollTop=panel.scrollHeight})})}
 function setBusyUI(value){const ownsRequest=Boolean(value&&activeRequestConversationId===active);$("stop").hidden=!ownsRequest;$("send").hidden=false;$("send").disabled=false;$("send").textContent=value?"↥":"↑";$("send").setAttribute("aria-label",value?"Queue message":"Send message");$("send").title=value?"Queue behind the active request":"Send message";$("composerHint").textContent=value?(ownsRequest?"SIFO is working — your next message will queue":"Another conversation is processing — this message will queue"):(queuedSends?queuedSends+" message(s) queued":"Enter to send · Shift + Enter for a new line");$("stop").disabled=false;$("stop").textContent="■　Stop"}
 function countVisibleCharacters(value){const text=String(value||"");if(typeof Intl!=="undefined"&&typeof Intl.Segmenter==="function")return Array.from(new Intl.Segmenter(undefined,{granularity:"grapheme"}).segment(text)).length;return Array.from(text).length}
 function updateGeneratedCharacterMetric(value){liveGeneratedText=String(value||"");const metric=$("metricGeneratedChars");if(metric)metric.textContent=countVisibleCharacters(liveGeneratedText).toLocaleString()}
 function updateMessageCharacterCount(textElement,countElement){const typingOnly=Boolean(textElement&&textElement.querySelector(".typing")&&String(textElement.textContent||"").trim()==="● ● ●");const visibleText=typingOnly?"":String(textElement&&textElement.textContent||"");const count=countVisibleCharacters(visibleText);if(countElement)countElement.textContent="Karakter: "+count.toLocaleString();return visibleText}
 function updateActivity(data){if(!data)return;const phases={starting:["Starting AI","Preparing the request for the local runtime"],planning:["Preparing response","Selecting a response route and gathering relevant context"],searching:["Searching public sources","Querying independent public search providers"],preparing:["Preparing conversation","Building the conversation template"],tokenizing:["Analyzing prompt","Counting input tokens"],prefill:["Processing context","Processing prompt tokens and building the KV cache"],generating:["Generating response","SIFO is generating the response token by token"],cancelling:["Stopping AI","Waiting for the active operation to reach a safe stopping point"],cancelled:["Generation stopped","The runtime accepted the stop request"],complete:["Response complete","SIFO has finished processing the request"]};const phase=data.phase||"starting";const fallback=phases[phase]||["Processing request",data.detail||"The SIFO runtime is working"];$("activityTitle").textContent=fallback[0];$("activityDetail").textContent=data.detail||fallback[1];const backendElapsed=Number(data.elapsed_seconds)||0;const clientElapsed=requestStartedAt?Math.max(0,(Date.now()-requestStartedAt)/1000):0;$("metricElapsed").textContent=Math.max(backendElapsed,clientElapsed).toFixed(1)+" s";$("metricPrompt").textContent=(Number(data.processed_prompt_tokens)||0)+" / "+(Number(data.prompt_tokens)||0);$("metricGenerated").textContent=String(Number(data.generated_tokens)||0);$("metricModel").textContent=data.model||"OLMo 3 1B";$("backendLabel").textContent=(data.backend||"Native")+" · LOCAL";const bar=$("statusProgress");if(phase==="prefill"&&Number(data.prompt_tokens)>0){bar.classList.remove("indeterminate");bar.style.width=Math.min(100,(Number(data.processed_prompt_tokens)||0)/Number(data.prompt_tokens)*100)+"%"}else{bar.classList.add("indeterminate");bar.style.width="35%"}$("statusLive").style.opacity=phase==="cancelling"||phase==="cancelled"?"0.4":"1"}
 async function pollActivity(requestId,conversationId){if(!requestId||!conversationId||!runtimeDispatchStartedAt||statusPollInFlight)return;statusPollInFlight=true;const pollController=new AbortController();const pollTimeout=setTimeout(()=>pollController.abort(),2500);try{const r=await fetch("/api/status?request_id="+encodeURIComponent(requestId),{cache:"no-store",signal:pollController.signal});if(r.ok){const data=await r.json();if(activeRequestId===requestId&&activeRequestConversationId===conversationId&&busy&&data.known){runtimeStatusAcknowledged=true;$("aiStatus").hidden=conversationId!==active;updateActivity(data)}}}catch{}finally{clearTimeout(pollTimeout);statusPollInFlight=false;if(activeRequestId===requestId&&activeRequestConversationId===conversationId&&busy&&!runtimeStatusAcknowledged&&!runtimeStartupTimedOut&&runtimeDispatchStartedAt&&Date.now()-runtimeDispatchStartedAt>=RUNTIME_STATUS_ACK_TIMEOUT_MS){runtimeStartupTimedOut=true;if(requestController)requestController.abort()}}}
 function startActivity(initialData,pollNative=true){const panel=$("aiStatus");const requestId=activeRequestId,conversationId=activeRequestConversationId;clearTimeout(statusHideTimer);liveGeneratedText="";activityConversationId=conversationId;runtimeDispatchStartedAt=0;runtimeStatusAcknowledged=!pollNative;runtimeStartupTimedOut=false;statusPollInFlight=false;panel.hidden=pollNative||conversationId!==active;requestStartedAt=Date.now();updateGeneratedCharacterMetric("");updateActivity(initialData||{phase:"starting",backend:"Vulkan model compute",model:"OLMo 3 1B",elapsed_seconds:0});clearInterval(statusPoller);if(pollNative)pollActivity(requestId,conversationId);statusPoller=setInterval(()=>{if(!busy||activeRequestId!==requestId||activeRequestConversationId!==conversationId)return;if(pollNative)pollActivity(requestId,conversationId);$("metricElapsed").textContent=((Date.now()-requestStartedAt)/1000).toFixed(1)+" s"},500)}
 function finishActivity(completed,summary=""){clearInterval(statusPoller);statusPoller=null;const finalCount=countVisibleCharacters(liveGeneratedText),wasSearch=busyLabel==="SEARCH";$("activityTitle").textContent=stopAccepted?(wasSearch?"Search stopped":"Generation stopped"):wasSearch?(completed?"Search complete":summary.startsWith("Search timed out")?"Search timed out":"Search ended"):completed?"Response complete":"Generation ended";$("activityDetail").textContent=wasSearch?(summary||(stopAccepted?"Search cancelled":"Search request finished")):finalCount.toLocaleString()+" visible characters · "+(completed?"final count":stopAccepted?"partial output":"partial output / error");$("statusLive").style.opacity="0.4";clearTimeout(statusHideTimer);$("aiStatus").hidden=true;activityConversationId=null;clearTimeout(statusHideTimer);statusHideTimer=null;activeRequestId=null;requestController=null;activeRequestConversationId=null;runtimeDispatchStartedAt=0;runtimeStatusAcknowledged=false;runtimeStartupTimedOut=false;statusPollInFlight=false;stopRequested=false;stopAccepted=false}
 async function stopGeneration(){if(!busy||!activeRequestId||activeRequestConversationId!==active)return;stopRequested=true;$("stop").disabled=true;$("stop").textContent="Stopping…";if(busyLabel==="SEARCH"){stopAccepted=true;if(requestController)requestController.abort();return}updateActivity({phase:"cancelling",detail:"Sending a cancellation request to the native runtime",backend:$("backendLabel").textContent.split(" · ")[0]});try{const response=await fetch("/api/cancel",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({request_id:activeRequestId})});let data={};try{data=await response.json()}catch{}if(!response.ok||!(data.accepted===true||data.cancelled===true)){stopRequested=false;stopAccepted=false;$("stop").disabled=false;$("stop").textContent="■　Stop";notify("The native runtime did not accept the stop request. Generation may still be active.");return}stopAccepted=true;updateActivity({phase:"cancelling",detail:"Stop accepted. Waiting for the native runtime to finish cancelling.",backend:$("backendLabel").textContent.split(" · ")[0]})}catch(error){stopRequested=false;stopAccepted=false;$("stop").disabled=false;$("stop").textContent="■　Stop";notify("Could not confirm the stop request. Generation may still be active.")}}

 function toggleSidebar(){
  if(window.matchMedia("(max-width:820px)").matches){
   const opened=$("side").classList.toggle("open");
   $("mobileOverlay").classList.toggle("open",opened);
   $("menu").setAttribute("aria-expanded",String(opened));
  }else{
   prefs.sidebarCollapsed=!Boolean(prefs.sidebarCollapsed);
   $("app").classList.toggle("sidebar-collapsed",prefs.sidebarCollapsed);
   $("menu").setAttribute("aria-expanded",String(!prefs.sidebarCollapsed));
   savePrefs();
  }
 }
 function closeMobileSidebar(){
  $("side").classList.remove("open");
  $("mobileOverlay").classList.remove("open");
  $("menu").setAttribute("aria-expanded","false");
 }
 async function readWebPage(sourceUrl,button){
  // Capture ownership before the network request. The user may switch chats
  // while extraction is in flight; the result must stay with its origin chat.
  if(!active){const freshChat={id:id(),messages:[],createdAt:new Date().toISOString(),hidden:false};chats.unshift(freshChat);active=freshChat.id;showHidden=false;save();render()}
  const targetConversationId=active;
  if(button){button.disabled=true;button.textContent="Reading…"}
  try{
   const params=new URLSearchParams({url:sourceUrl});
   const response=await fetch("/api/web-page?"+params.toString(),{cache:"no-store"});
   const page=await response.json();
   if(!response.ok)throw new Error(page.error||("Source retrieval failed with HTTP "+response.status));
   const conversation=chats.find(item=>item.id===targetConversationId);
   if(!conversation)throw new Error("The source conversation no longer exists.");
   conversation.messages.push({role:"web_page",page});
   save();render();
   notify("Source page added to chat independently of SIFO AI.");
  }catch(error){
   try{
    const url=new URL(String(sourceUrl||""));
    const safeUrl=safeOriginalResourceUrl(url.href,url.href,"resource");
    if(!safeUrl)throw error;
    const conversation=chats.find(item=>item.id===targetConversationId);
    if(!conversation)throw error;
    conversation.messages.push({role:"web_page",page:{
     title:url.hostname||"Source website",url:safeUrl,domain:url.hostname||"",
     content:"",reader_error:String(error.message||error)
    }});
    save();render();
    notify("Text extraction failed; opening a live website view inside this chat.");
   }catch(fallbackError){
    notify("Could not open this source in chat: "+String(fallbackError.message||fallbackError));
   }
  }finally{
   if(button){button.disabled=false;button.textContent="Show article in chat"}
  }
 }
 function safeOriginalResourceUrl(value,baseUrl,kind="resource"){
  const raw=String(value??"").trim();
  if(!raw||raw.startsWith("#"))return raw;
  if(kind==="link"&&/^(?:mailto|tel):/i.test(raw))return raw;
  if(kind==="image"&&/^data:image\/(?:png|jpe?g|gif|webp|avif);base64,/i.test(raw))return raw;
  try{
   const url=new URL(raw,baseUrl);
   if(!["http:","https:"].includes(url.protocol)||url.username||url.password)return "";
   const host=url.hostname.toLowerCase().replace("[","").replace("]","");
   if(host==="localhost"||host==="localhost.localdomain"||host.endsWith(".localhost")||host.endsWith(".local")||host.endsWith(".internal"))return "";
   const octets=host.split(".");
   if(octets.length===4&&octets.every(part=>/^[0-9]{1,3}$/.test(part)&&Number(part)<=255)){
    const [a,b]=octets.map(Number);
    if(a===0||a===10||a===127||a>=224||(a===169&&b===254)||(a===172&&b>=16&&b<=31)||(a===192&&b===168)||(a===100&&b>=64&&b<=127)||(a===198&&(b===18||b===19)))return "";
   }
   if(host==="::"||host==="::1"||host.startsWith("fc")||host.startsWith("fd")||host.startsWith("fe80:")||host.startsWith("::ffff:127."))return "";
   return url.href;
  }catch{return ""}
 }
 function sanitizeOriginalInlineStyle(value){
  const allowed=new Set(["color","background-color","font-size","font-weight","font-style","font-family","line-height","text-align","text-decoration","vertical-align","white-space","word-break","overflow-wrap","width","max-width","min-width","height","max-height","margin","margin-top","margin-right","margin-bottom","margin-left","padding","padding-top","padding-right","padding-bottom","padding-left","border","border-top","border-right","border-bottom","border-left","border-width","border-style","border-color","border-radius","border-collapse","table-layout","object-fit","object-position","list-style-type","list-style-position","float","clear"]);
  return String(value??"").split(";").map(part=>{
   const at=part.indexOf(":");if(at<1)return "";
   const name=part.slice(0,at).trim().toLowerCase(),raw=part.slice(at+1).trim();
   if(!allowed.has(name)||!raw||/[\u0000-\u001f]/.test(raw))return "";
   if(/url\s*\(|expression\s*\(|javascript:|vbscript:|behavior\s*:|!important|var\s*\(/i.test(raw))return "";
   if(/position|z-index|display|visibility|opacity|filter|transform|animation|transition/i.test(name))return "";
   return name+":"+raw;
  }).filter(Boolean).join(";");
 }
 function sanitizeOriginalSourceNode(node,baseUrl){
  if(node.nodeType===Node.TEXT_NODE)return document.createTextNode(node.nodeValue??"");
  if(node.nodeType!==Node.ELEMENT_NODE)return null;
  const tag=node.tagName.toUpperCase();
  if(["SCRIPT","STYLE","NOSCRIPT","OBJECT","EMBED","APPLET","PORTAL","FOREIGNOBJECT","SVG","MATH","CANVAS","TEMPLATE","LINK","META","BASE"].includes(tag))return null;
  if(tag==="IFRAME"){
   const href=safeOriginalResourceUrl(node.getAttribute("src"),baseUrl,"resource");
   if(!href)return null;
   const link=document.createElement("a");link.href=href;link.rel="noopener noreferrer";
   link.textContent=node.getAttribute("title")||"Embedded content — open source";return link;
  }
  if(tag==="FORM"){
   const fragment=document.createDocumentFragment();
   Array.from(node.childNodes).forEach(child=>{const safe=sanitizeOriginalSourceNode(child,baseUrl);if(safe)fragment.appendChild(safe)});
   return fragment;
  }
  const allowed=new Set(["A","ABBR","ARTICLE","ASIDE","B","BDI","BDO","BLOCKQUOTE","BR","CAPTION","CITE","CODE","DD","DEL","DETAILS","DFN","DIV","DL","DT","EM","FIGCAPTION","FIGURE","H1","H2","H3","H4","H5","H6","HR","I","IMG","INS","KBD","LI","MAIN","MARK","OL","P","PICTURE","PRE","Q","S","SAMP","SECTION","SMALL","SOURCE","SPAN","STRONG","SUB","SUMMARY","SUP","TABLE","TBODY","TD","TFOOT","TH","THEAD","TR","U","UL","VIDEO","AUDIO"]);
  if(!allowed.has(tag)){
   const fragment=document.createDocumentFragment();
   Array.from(node.childNodes).forEach(child=>{const safe=sanitizeOriginalSourceNode(child,baseUrl);if(safe)fragment.appendChild(safe)});
   return fragment;
  }
  const clone=document.createElement(tag.toLowerCase());
  const title=node.getAttribute("title");if(title)clone.title=title.slice(0,500);
  const alt=node.getAttribute("alt");if(tag==="IMG"&&alt)clone.alt=alt.slice(0,1000);
  if(tag==="A"){
   const href=safeOriginalResourceUrl(node.getAttribute("href"),baseUrl,"link");
   if(href){clone.href=href;clone.rel="noopener noreferrer"}
  }
  if(tag==="IMG"||tag==="SOURCE"||tag==="VIDEO"||tag==="AUDIO"){
   const lazy=["data-original","data-src","data-lazy-src","data-original-src","data-image-url"].map(k=>node.getAttribute(k)).find(v=>String(v||"").trim());
   const src=lazy||node.getAttribute("src");
   const resourceUrl=safeOriginalResourceUrl(src,baseUrl,tag==="VIDEO"||tag==="AUDIO"?"resource":"image");
   if(resourceUrl)clone.src=resourceUrl;
   const srcset=node.getAttribute("srcset")||node.getAttribute("data-srcset");
   if((tag==="IMG"||tag==="SOURCE")&&srcset&&!/^data:image\//i.test(srcset)){
    const candidates=srcset.split(",").map(candidate=>{
     const match=candidate.trim().match(/^(\S+)(\s+.*)?$/);if(!match)return "";
     const resolved=safeOriginalResourceUrl(match[1],baseUrl,"image");
     return resolved?resolved+(match[2]||""):"";
    }).filter(Boolean);
    if(candidates.length)clone.srcset=candidates.join(", ");
   }
   if(tag==="IMG"){clone.loading="lazy";clone.decoding="async";clone.referrerPolicy="no-referrer";clone.style.maxWidth="100%";clone.style.height="auto"}
  }
  if(tag==="TD"||tag==="TH"){
   for(const key of ["colspan","rowspan","scope","headers"]){const value=node.getAttribute(key);if(value&&/^[A-Za-z0-9 _-]{1,80}$/.test(value))clone.setAttribute(key,value)}
  }
  if(tag==="OL"){const start=node.getAttribute("start");if(start&&/^-?\d{1,6}$/.test(start))clone.start=Number(start)}
  if(tag==="VIDEO"||tag==="AUDIO"){clone.controls=true;clone.preload="metadata";clone.removeAttribute("autoplay")}
  if(tag==="SOURCE"){
   const media=node.getAttribute("media");if(media)clone.media=media.slice(0,200);
   const type=node.getAttribute("type");if(type&&/^[\w.+/-]+$/.test(type))clone.type=type;
  }
  const style=sanitizeOriginalInlineStyle(node.getAttribute("style"));if(style)clone.setAttribute("style",style);
  if(tag==="IMG"||tag==="SOURCE")return clone;
  Array.from(node.childNodes).forEach(child=>{const safe=sanitizeOriginalSourceNode(child,baseUrl);if(safe)clone.appendChild(safe)});
  return clone;
 }
 function renderOriginalSourceMarkup(container,markup,sourceUrl){
  const parsed=new DOMParser().parseFromString(String(markup??""),"text/html");
  const fragment=document.createDocumentFragment();
  if(parsed.body)Array.from(parsed.body.childNodes).forEach(node=>{
   const safe=sanitizeOriginalSourceNode(node,sourceUrl);if(safe)fragment.appendChild(safe);
  });
  if(!fragment.childNodes.length)throw new Error("The source page has no safe renderable content.");
  Array.from(fragment.querySelectorAll("table")).forEach(table=>{
   if(table.parentElement?.closest("table"))return;
   const wrapper=document.createElement("div");wrapper.className="web-original-table";
   table.parentNode.insertBefore(wrapper,table);wrapper.appendChild(table);
  });
  container.replaceChildren(fragment);
  container.onclick=event=>{
   const anchor=event.target instanceof Element?event.target.closest("a"):null;
   if(!anchor||!container.contains(anchor))return;
   const href=safeOriginalResourceUrl(anchor.getAttribute("href")||anchor.href,sourceUrl,"link");
   if(!href||!/^https?:\/\//i.test(href)){event.preventDefault();return}
   event.preventDefault();
   readOriginalWebPage(href,null,container);
  };
 }
  async function mountLiveWebsiteInline(container,sourceUrl,readerError=""){
   const requestedUrl=safeOriginalResourceUrl(sourceUrl,window.location.href,"resource");
   if(!requestedUrl){
    const blocked=document.createElement("p");blocked.className="web-original-error";
    blocked.textContent="This source URL is not a safe public web address.";
    container.replaceChildren(blocked);return;
   }
   const note=document.createElement("p");note.className="web-chat-footer";
   note.textContent="Checking that the destination is public before opening it inside SIFO chat…";
   if(readerError)note.title=String(readerError).slice(0,500);
   container.replaceChildren(note);
   try{
    const response=await fetch("/api/web-frame-check?"+new URLSearchParams({url:requestedUrl}),{
     cache:"no-store",credentials:"same-origin",headers:{Accept:"application/json"}
    });
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||("Destination validation failed with HTTP "+response.status));
    const safeUrl=safeOriginalResourceUrl(data.url,window.location.href,"resource");
    if(!safeUrl)throw new Error("The server did not approve a safe public destination.");
    note.textContent="Restricted live website view inside SIFO chat. Some sites prohibit embedding or require a browser session.";
    const frame=document.createElement("iframe");frame.className="web-live-frame";
    frame.title="Live website view";frame.loading="lazy";frame.referrerPolicy="no-referrer";
    frame.setAttribute("sandbox","allow-scripts allow-same-origin allow-forms");
    frame.src=safeUrl;
    container.replaceChildren(note,frame);
   }catch(error){
    const blocked=document.createElement("p");blocked.className="web-original-error";
    blocked.textContent="Could not open a live in-chat view: "+String(error?.message||error);
    container.replaceChildren(note,blocked);
   }
  }
 async function readOriginalWebPage(sourceUrl,button,container){
  if(button){button.disabled=true;button.textContent="Loading complete page…"}
  try{
   const url=new URL(String(sourceUrl||""));
   if(!["http:","https:"].includes(url.protocol)||url.username||url.password)throw new Error("A public HTTP/HTTPS source URL is required.");
   const response=await fetch("/api/web-reader?"+new URLSearchParams({url:url.href}),{cache:"no-store",credentials:"same-origin",headers:{Accept:"text/html,application/xhtml+xml"}});
   if(!response.ok){
    let message="HTTP "+response.status;
    try{const data=await response.json();message=data.error||message}catch{}
    throw new Error(message);
   }
   const markup=await response.text();
   if(!markup)throw new Error("The source returned an empty page.");
   const finalUrl=safeOriginalResourceUrl(response.headers.get("X-SIFO-Source-URL")||url.href,url.href,"resource")||url.href;
   renderOriginalSourceMarkup(container,markup,finalUrl);
   if(button)button.textContent="Reload complete page";
  }catch(error){
   const notice=document.createElement("p");notice.className="web-original-error";
   notice.textContent="Could not load the full source page: "+String(error?.message||error);
   await mountLiveWebsiteInline(container,sourceUrl,notice.textContent);
   if(button)button.textContent="Retry full page";
  }finally{if(button)button.disabled=false}
 }
 function renderWebPageMessage(item){
  const page=item.page||{};
  const row=document.createElement("article");row.className="msg web-chat-msg web-page-msg";
  const avatar=document.createElement("div");avatar.className="avatar";avatar.textContent="↗";
  const body=document.createElement("div");body.className="web-page-body";
  const top=document.createElement("div");top.className="web-chat-topline";
  const label=document.createElement("span");label.className="web-chat-label";label.textContent="SOURCE PAGE · INDEPENDENT · NOT SENT TO AI";
  top.append(label);
  const title=document.createElement("h3");title.className="web-chat-query";title.textContent=String(page.title||"Source page");
  const meta=document.createElement("p");meta.className="web-chat-meta";const stamp=page.retrieved_at?new Date(page.retrieved_at):null;meta.textContent=String(page.domain||"Public source")+(stamp&&!Number.isNaN(stamp.getTime())?" · Retrieved "+stamp.toLocaleString():"");
  const original=document.createElement("p");original.className="web-page-link";original.textContent=String(page.url||"Original source URL unavailable");
  const content=document.createElement("div");content.className="web-page-content";content.textContent=String(page.content||page.reader_error||"No readable text was extracted from this page.");
  const note=document.createElement("div");note.className="web-chat-footer";note.textContent=page.reader_error?"The text reader could not extract this source. Use the live-site button below for an embedded view when the website permits it.":"Readable public-page extract · not included in AI prompts.";
  const saveSource=document.createElement("button");saveSource.type="button";saveSource.className="knowledge-save";saveSource.textContent=page.sifoMemorySaved?"Saved to review queue":(page.content?"Save extracted text to SIFO memory":"Save source metadata to SIFO memory");saveSource.disabled=Boolean(page.sifoMemorySaved);
  saveSource.onclick=()=>saveKnowledgeSource(page,"web_page",{provider:"SIFO web reader"},saveSource);
  const fullPage=document.createElement("button");fullPage.type="button";fullPage.className="web-original-button";fullPage.textContent=page.reader_error?"Retry text extraction":"Read full page in chat";
  const livePage=document.createElement("button");livePage.type="button";livePage.className="web-original-button";livePage.textContent=page.reader_error?"Try live website inside chat":"View live website in chat";
  const fullPageContent=document.createElement("div");fullPageContent.className="web-original-content";
  fullPage.onclick=()=>readOriginalWebPage(page.url,fullPage,fullPageContent);
  livePage.onclick=()=>mountLiveWebsiteInline(fullPageContent,page.url,page.reader_error||"");
  body.append(top,title,meta,original,content,note,saveSource,fullPage,livePage,fullPageContent);row.append(avatar,body);return row;
 }
 function selectedFontStack(value){
  if(value==="serif")return "serif";
  if(value==="mono")return "ui-monospace, SFMono-Regular, monospace";
  if(value==="system"||!value)return 'system-ui, "Noto Sans", "DejaVu Sans", sans-serif';
  const family=String(value).replace(/[\u0000-\u001f\u007f"\\]/g,"").trim();
  return family?'"'+family+'", sans-serif':'system-ui, "Noto Sans", "DejaVu Sans", sans-serif';
 }
 function applyPrefs(){
  const root=document.documentElement;
  const fontSize=Math.max(13,Math.min(48,Number(prefs.fontSize)||15));
  prefs.fontSize=fontSize;
  root.dataset.theme=prefs.theme;
  root.dataset.accent=prefs.accent;
  root.dataset.font=["system","serif","mono"].includes(prefs.font)?prefs.font:"custom";
  root.style.setProperty("--font",selectedFontStack(prefs.font));
  root.style.setProperty("--font-size",fontSize+"px");
  root.style.setProperty("--ui-font-scale",String(Math.min(1.5,Math.max(1,fontSize/22))));
  $("app").classList.toggle("sidebar-collapsed",Boolean(prefs.sidebarCollapsed));
  $("theme").value=prefs.theme;
  $("font").value=prefs.font;
  $("fontSize").value=fontSize;
  $("fontValue").textContent=fontSize+" px";
  document.querySelectorAll(".accent-choice").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.value===prefs.accent)));
  $("temp").value=prefs.temperature;
  $("repeatPenalty").value=prefs.repeatPenalty;
  $("contextTokens").value=prefs.contextTokens;
  $("topP").value=prefs.topP;
  $("tokens").value=prefs.tokens;
  $("autoWebSearch").checked=prefs.autoWebSearch!==false;
  $("autoWebSearch").onchange=()=>{prefs.autoWebSearch=$("autoWebSearch").checked;savePrefs();notify(prefs.autoWebSearch?"SIFO may search public sources when evidence is insufficient.":"Automatic web research is off.")};
 $("memoryEnabled").checked=prefs.memoryEnabled!==false;
  $("memoryReviewedOnly").checked=prefs.memoryReviewedOnly!==false;
  $("autoSaveChats").checked=prefs.autoSaveChats===true;
  $("autoSaveSearchSources").checked=prefs.autoSaveSearchSources===true;
 }
 async function loadSystemFonts(){
  const status=$("fontStatus"),select=$("font");
  try{
   const response=await fetch("/api/fonts",{cache:"no-store"});
   const data=await response.json();
   if(!response.ok)throw new Error(data.error||"System font list is unavailable");
   const families=Array.isArray(data.families)?data.families:[];
   const known=new Set(Array.from(select.options,option=>option.value));
   for(const family of families){
    if(typeof family!=="string"||!family.trim()||known.has(family))continue;
    const option=document.createElement("option");
    option.value=family;
    option.textContent=family;
    option.style.fontFamily=selectedFontStack(family);
    select.add(option);
    known.add(family);
   }
   if(!known.has(prefs.font)){
    prefs.font="system";
    savePrefs();
   }
   status.textContent=data.available
    ? families.length.toLocaleString()+" font families detected on this GNU/Linux system."
    : "fontconfig is unavailable; showing generic fallback fonts.";
   applyPrefs();
  }catch(error){
   status.textContent="Could not load system fonts: "+String(error.message||error);
   applyPrefs();
  }
 }
 function renderHistory(){const h=$("history");h.innerHTML="";const term=$("search").value.trim().toLowerCase();const visible=chats.filter(c=>Boolean(c.hidden)===showHidden).filter(c=>!term||title(c).toLowerCase().includes(term));$("chatCount").textContent=String(visible.length);$("activeTab").classList.toggle("active",!showHidden);$("hiddenTab").classList.toggle("active",showHidden);
  if(!visible.length){const empty=document.createElement("div");empty.className="empty-history";empty.textContent=term?"No matching conversations found.":(showHidden?"There are no hidden conversations yet.":"No conversations yet. Start a new chat.");h.append(empty);return}
  visible.forEach(c=>{const row=document.createElement("div");row.className="chat-item"+(c.id===active?" active":"");const open=document.createElement("button");open.type="button";open.className="chat-open";open.textContent=title(c);open.title=title(c);open.onclick=()=>{active=c.id;save();render();closeMobileSidebar()};const action=document.createElement("button");action.type="button";action.className="chat-action";action.textContent=showHidden?"↶":"×";action.title=showHidden?"Restore conversation":"Hide from active list (messages are preserved)";action.setAttribute("aria-label",action.title);action.onclick=()=>{if(showHidden)restoreChat(c.id);else hideChat(c.id)};row.append(open,action);h.append(row)})
 }
 async function navigateWebSearchPage(item,page,button){
  const search=item.search||{};
  const conversation=chats.find(chat=>Array.isArray(chat.messages)&&chat.messages.includes(item));
  if(!conversation){notify("The source conversation no longer exists.");return}
  if(button){button.disabled=true;button.textContent="Loading…"}
  try{
   const params=new URLSearchParams({q:String(search.query||""),type:String(search.type||"web"),page:String(page)});
   if(search.source)params.set("source",search.source);
   const response=await fetch("/api/web-search?"+params.toString(),{cache:"no-store"});
   const data=await response.json();
   if(!response.ok)throw new Error(data.error||("Search failed with HTTP "+response.status));
   item.search={...search,provider:data.provider||search.provider||"DuckDuckGo",results:Array.isArray(data.results)?data.results:[],page:Number(data.page)||page,has_more:Boolean(data.has_more),searchedAt:new Date().toISOString()};
   save();
   if(active===conversation.id)render();
  }catch(error){notify("Could not load search page: "+String(error.message||error))}
  finally{if(button){button.disabled=false;button.textContent=page<Number(search.page||1)?"← Prev":"Next →"}}
 }

 function renderWebSearchMessage(item){
  const search=item.search||{},results=Array.isArray(search.results)?search.results:[];
  const row=document.createElement("article");row.className="msg web-chat-msg";
  const avatar=document.createElement("div");avatar.className="avatar";avatar.textContent="⌕";
  const body=document.createElement("div");body.className="web-chat-body";
  const top=document.createElement("div");top.className="web-chat-topline";
  const isWikipediaLookup=search.source==="wikipedia";
  const label=document.createElement("span");label.className="web-chat-label";label.textContent=isWikipediaLookup?"WIKIPEDIA · DIRECT · NOT SENT TO AI":"WEB SEARCH · INDEPENDENT · NOT SENT TO AI";
  const count=document.createElement("span");count.className="web-chat-count";count.textContent=results.length+" results";
  top.append(label,count);
  const query=document.createElement("h3");query.className="web-chat-query";query.textContent=String(search.query||"Web search");
  const page=Number(search.page)||1;
  const meta=document.createElement("p");meta.className="web-chat-meta";const date=search.searchedAt?new Date(search.searchedAt):null;meta.textContent=(search.type==="news"?"News search":"Web search")+" · "+String(search.provider||"DuckDuckGo")+" · Page "+page+(date&&!Number.isNaN(date.getTime())?" · "+date.toLocaleString():"");
  const list=document.createElement("div");list.className="web-chat-results";
  results.forEach(result=>{
   if(!result||typeof result.url!=="string")return;
   let parsed;try{parsed=new URL(result.url)}catch{return}
   if(!["http:","https:"].includes(parsed.protocol))return;
   const card=document.createElement("article");card.className="web-chat-result";
   const source=document.createElement("div");source.className="web-chat-source";source.textContent=String(result.source||result.domain||parsed.hostname);if(result.source&&result.domain&&String(result.source).toLowerCase()!==String(result.domain).toLowerCase()){const host=document.createElement("span");host.className="web-chat-date";host.textContent=String(result.domain);source.append(host)}
   if(result.research_angle){const angle=document.createElement("span");angle.className="web-chat-date";angle.textContent="Research angle: "+String(result.research_angle);source.append(angle)}
   if(result.date){const published=document.createElement("span");published.className="web-chat-date";published.textContent="Published: "+String(result.date);source.append(published)}
   const read=document.createElement("button");read.type="button";read.className="web-chat-read";read.textContent="Show article in chat";read.onclick=()=>readWebPage(parsed.href,read);
   const link=document.createElement("button");link.type="button";link.className="web-chat-link";link.textContent=String(result.title||parsed.hostname);link.onclick=()=>readWebPage(parsed.href,read);
   const snippet=document.createElement("p");snippet.className="web-chat-snippet";snippet.textContent=String(result.snippet||"No description is available for this result.");
   const imageUrl=safeExternalUrl(result.image_url);
   if(isWikipediaLookup&&imageUrl&&imageUrl.hostname==="upload.wikimedia.org"){
    const image=document.createElement("img");image.className="web-chat-image";image.src=imageUrl.href;
    image.alt=String(result.title||"Wikipedia article image");image.loading="lazy";image.decoding="async";image.referrerPolicy="no-referrer";card.append(source,image);
   }else card.append(source);
   const sourceKind=isWikipediaLookup?"wikipedia":(search.type==="news"?"news":"web");
   const saveSource=document.createElement("button");saveSource.type="button";saveSource.className="knowledge-save";saveSource.textContent=result.sifoMemorySaved?"Saved to review queue":"Save to SIFO memory";saveSource.disabled=Boolean(result.sifoMemorySaved);
   saveSource.onclick=()=>saveKnowledgeSource(result,sourceKind,{provider:search.provider,query:search.query},saveSource);
   card.append(link,snippet,read,saveSource);list.append(card);
  });
  if(!list.children.length){const empty=document.createElement("div");empty.className="web-chat-result";empty.textContent="No usable results were returned for this search.";list.append(empty)}
  const footer=document.createElement("div");footer.className="web-chat-footer";
  footer.textContent="Search results are saved with this conversation and excluded from AI prompts.";
  if(isWikipediaLookup){
   const notice=document.createElement("div");notice.className="web-chat-wiki-notice";
   const heading=document.createElement("strong");heading.textContent="Ditemukan langsung di Wikipedia";
   const note=document.createElement("span");note.textContent="Tanpa AI untuk pencarian ini";
   notice.append(heading,note);
   const section=document.createElement("div");section.className="web-chat-wiki-section";section.textContent="Halaman Wikipedia";
   body.append(notice,top,query,meta,section,list,footer);
  }else body.append(top,query,meta,list,footer);
  if(page>1||search.has_more){
   const pagination=document.createElement("div");pagination.className="search-pagination";
   const previous=document.createElement("button");previous.type="button";previous.className="search-page-button";previous.textContent="← Prev";previous.disabled=page<=1;
   previous.onclick=()=>navigateWebSearchPage(item,page-1,previous);
   const status=document.createElement("span");status.className="search-page-status";status.textContent="Page "+page;
   const next=document.createElement("button");next.type="button";next.className="search-page-button";next.textContent="Next →";next.disabled=!search.has_more;
   next.onclick=()=>navigateWebSearchPage(item,page+1,next);
   pagination.append(previous,status,next);body.append(pagination);
  }
  row.append(avatar,body);return row;
 }

 function detectDirectSearch(value){
  let text=String(value||"").normalize("NFKC").replace(/\s+/g," ").trim();
  if(!text||text.length>20000)return null;
  const aliases={"arai":"cari","carii":"cari","carri":"cari","gambara":"gambar","gambarr":"gambar"};
  text=text.replace(/\b(arai|carii|carri|gambara|gambarr)\b/gi,match=>aliases[match.toLowerCase()]||match);
  const actionPattern=/^\s*(?:(?:please|tolong|can you|could you|bisakah kamu)\s+)?(?:cari(?:kan)?|temukan|tampilkan|perlihatkan|lihat|find|search(?:\s+for)?|look\s+(?:for|up)|get|collect|fetch|download|research|verify|check|periksa|telusuri|riset|baca|read|open|play|listen(?:\s+to)?|putar|dengarkan|dengerin)\b/i;
  const hasAction=actionPattern.test(text);
  const question=/^\s*(?:(?:please|tolong)\s+)?(?:how|why|what|where|when|who|explain|describe|tell me|jelaskan|terangkan|siapa(?:kah)?|apa(?:kah)?|bagaimana|mengapa|kenapa|kapan|di\s+mana|dimana)\b/i.test(text)
   ||/^\s*(?:can|could|would|will)\s+you\s+(?:please\s+)?(?:explain|describe|tell me about|clarify)\b/i.test(text);
  const conversational=/^\s*(?:i|we|you|he|she|they|it|aku|saya|kami|kita|kamu|dia)\s+(?:love|like|enjoy|prefer|hate|remember|watch|watching|listen(?:ing)?\s+to|suka|gemar|menyukai|menonton|mendengarkan)\b/i.test(text);
  const mediaPatterns=[
   ["video",/\b(?:music\s+videos?|videos?|clips?|klip(?:-klip)?|rekaman video|gameplay videos?)\b/i],
   ["image",/\b(?:photos?|photographs?|pictures?|pics?|images?|wallpapers?|foto(?:-foto|nya)?|gambar(?:nya)?|potret)\b/i],
   ["audio",/\b(?:audio|lagu(?:-lagu)?|musik|music|songs?|tracks?|soundtracks?|podcasts?|suara|rekaman suara)\b/i]
  ];
  const matches=mediaPatterns.map(([kind,pattern])=>({kind,match:pattern.exec(text)})).filter(item=>item.match);
  if(matches.length){
   matches.sort((a,b)=>a.match.index-b.match.index);
   const startsMedia=/^\s*(?:(?:a|an|all|some|the|beberapa|semua|kumpulan)\s+)?(?:photos?|photographs?|pictures?|pics?|images?|wallpapers?|foto|gambar|potret|videos?|clips?|klip|audio|lagu|musik|music|songs?|tracks?|podcasts?|suara)\b/i.test(text);
   const endsMedia=/\b(?:photos?|photographs?|pictures?|pics?|images?|wallpapers?|foto(?:-foto|nya)?|gambar(?:nya)?|potret|videos?|clips?|klip(?:-klip)?|audio|lagu(?:-lagu)?|musik|music|songs?|tracks?|soundtracks?|podcasts?|suara)\s*[?.!,]*$/i.test(text);
   if((hasAction||startsMedia||endsMedia)&&!conversational&&(!question||startsMedia)){
    const kind=matches[0].kind;
    let query=text.replace(actionPattern,"");
    query=query
     .replace(/\b(?:from\s+all\s+(?:sources|sites)|dari\s+semua\s+sumber|show\s+(?:me\s+)?(?:only\s+)?(?:the\s+)?(?:photos?|pictures?|images?|videos?|audio)|tampilkan\s+(?:hanya\s+)?(?:semua\s+)?(?:foto|gambar|video|audio)(?:nya)?\s*(?:saja|only)?)\b/gi," ")
     .replace(/\b(?:photos?|photographs?|pictures?|pics?|images?|wallpapers?|foto(?:-foto|nya)?|gambar(?:nya)?|gambara|gambarr|potret|videos?|clips?|klip|audio|lagu(?:-lagu)?|musik|music|songs?|tracks?|soundtracks?|podcasts?|suara|rekaman suara)\b/gi," ")
     .replace(/\b(?:youtube|you\s*tube|youtu\.be|odysee|peer\s*tube|peertube|bilibili|bili\s*bili|b23\.tv|vimeo|daily\s*motion|dailymotion)\b/gi," ")
     .replace(/\b(?:please|tolong|can|could|you|a|an|the|some|all|of|for|from|to|by|on|in|me|about|tentang|mengenai|untuk|dari|di|ke|dan|and|with|saja|only|just|online|internet|web)\b/gi," ")
     .replace(/\s+/g," ").replace(/^[\s,.:;!?-]+|[\s,.:;!?-]+$/g,"").trim();
    if(query)return {kind,query:query.slice(0,400)};
   }
  }
  const videoPlatform=/\b(?:youtube|you\s*tube|youtu\.be|bilibili|bili\s*bili|odysee|peertube|peer\s*tube|vimeo|dailymotion)\b/i.test(text);
  if(!matches.length&&hasAction&&videoPlatform&&!conversational&&!question){
   const query=text.replace(actionPattern,"")
    .replace(/\b(?:youtube|you\s*tube|youtu\.be|bilibili|bili\s*bili|odysee|peertube|peer\s*tube|vimeo|dailymotion|please|tolong|can|could|you|on|in|from|the|for|to|me|and|with)\b/gi," ")
    .replace(/\s+/g," ").replace(/^[\s,.:;!?-]+|[\s,.:;!?-]+$/g,"").trim();
   if(query)return {kind:"video",query:query.slice(0,400)};
  }
  const fandomMarker=/\b(?:fandom|wikia)\b/i.test(text);
  const wikiMarker=/\bwikipedia\b/i.test(text)||(/\bwiki\b/i.test(text)&&!fandomMarker);
  const grokipediaMarker=/\bgrokipedia\b/i.test(text);
  const officialMarker=/\b(?:official\s+(?:website|web\s*site|site|source|sources)|situs\s+resmi|laman\s+resmi|sumber\s+resmi)\b/i.test(text);
  const webMarker=/\b(?:web|internet|online|web\s+research|riset\s+web|pencarian\s+web)\b/i.test(text);
  const newsMarker=/\b(?:news|berita|headlines?)\b/i.test(text);
  const sourcePrefix=text.match(/^\s*(wikipedia|wiki|fandom|wikia|grokipedia)\s*[:\-]\s*(.+)$/i);
  const wikiSuffix=/\b(?:on|in|from|di|dari)\s+(?:the\s+)?(?:english\s+)?wikipedia\b/i.test(text);
  const hasSource=wikiMarker||fandomMarker||grokipediaMarker||officialMarker||webMarker||newsMarker;
  if((hasSource&&(hasAction||sourcePrefix||question||wikiSuffix))&&!conversational){
   let subject=text.replace(actionPattern,"");
   subject=subject.replace(/^\s*(?:wikipedia|wiki|fandom|wikia|grokipedia)\s*[:\-]\s*/i,"");
   subject=subject
    .replace(/\b(?:on|in|from|at|via|di|dalam|dari)\s+(?:the\s+)?(?:english\s+)?(?:wikipedia|wiki|fandom|wikia|grokipedia)\b/gi," ")
    .replace(/\b(?:wikipedia|wiki|fandom|wikia|grokipedia|news|berita|headlines?|latest|terbaru|terkini|official\s+(?:website|web\s*site|site|source|sources)|situs\s+resmi|laman\s+resmi|sumber\s+resmi|web\s+research|riset\s+web|pencarian\s+web|internet|online|the\s+web|web|sources?|references?|citations?|sumber|referensi|bukti)\b/gi," ")
    .replace(/\b(?:please|tolong|can|could|you|me|the|all|some|on|in|from|at|via|di|dalam|dari|dan|and|with|tentang|mengenai|about|untuk|ke)\b/gi," ")
    .replace(/\s+/g," ").replace(/^[\s,.:;!?-]+|[\s,.:;!?-]+$/g,"").trim();
   if(subject){
    const filters=[];
    let directSource="";
    if(wikiMarker){
     if(/\b(?:bahasa\s+indonesia|indonesian\s+wikipedia|id\.wikipedia)\b/i.test(text))filters.push("site:id.wikipedia.org");
     else if(/\benglish\s+wikipedia\b/i.test(text))filters.push("site:en.wikipedia.org");
     else directSource="wikipedia";
    }
    if(fandomMarker)filters.push("(site:fandom.com OR site:wikia.com)");
    if(grokipediaMarker)filters.push("site:grokipedia.com");
    if(officialMarker)filters.push('("official website" OR "official source")');
    const filter=filters.length===1?filters[0]:filters.length>1?"("+filters.join(" OR ")+")":"";
    const direct={kind:newsMarker?"news":"web",query:(subject+(filter?" "+filter:"")).slice(0,600)};
    if(directSource)direct.source=directSource;
    return direct;
   }
  }
  if(hasAction&&!conversational&&!question){
   let query=text.replace(actionPattern,"")
    .replace(/\b(?:on\s+the\s+web|from\s+the\s+web|from\s+web|search\s+online|search\s+the\s+web|search\s+the\s+internet|online|di\s+internet|di\s+web|latest|latest\s+news|terbaru|terkini|please|tolong|about|tentang|mengenai|for|of)\b/gi," ")
    .replace(/\s+/g," ").replace(/^[\s,.:;!?-]+|[\s,.:;!?-]+$/g,"").trim();
   if(query)return {kind:newsMarker?"news":"web",query:query.slice(0,600)};
  }
  return null;
 }
function safeExternalUrl(value){
  if(typeof value!=="string"||!value.trim())return null;
  try{const parsed=new URL(value);return parsed.protocol==="https:"?parsed:null}catch{return null}
 }
 async function performDirectSearch(direct,signal){
  const params=new URLSearchParams({q:direct.query,type:direct.kind});
  if(direct.source)params.set("source",direct.source);
  if(direct.kind==="web"||direct.kind==="news"){
   const response=await fetch("/api/web-search?"+params.toString(),{signal,cache:"no-store"});
   const data=await response.json();
   if(!response.ok)throw new Error(data.error||("Search failed with HTTP "+response.status));
   return {role:"web_search",search:{query:direct.query,type:direct.kind,source:data.source||direct.source||"",provider:data.provider||"DuckDuckGo",results:Array.isArray(data.results)?data.results:[],page:Number(data.page)||1,has_more:Boolean(data.has_more),searchedAt:new Date().toISOString()}};
  }
  params.set("page","1");
  const response=await fetch("/api/media-search?"+params.toString(),{signal,cache:"no-store"});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||("Media search failed with HTTP "+response.status));
  return {role:"media_search",media:{kind:direct.kind,query:direct.query,provider:data.provider||"SIFO media search",results:Array.isArray(data.results)?data.results:[],page:Number(data.page)||1,has_more:Boolean(data.has_more),seen_pages:direct.kind==="video"?[1]:[],view_page:1,image_count:Number(data.image_count)||0,archive_url:typeof data.archive_url==="string"?data.archive_url:"",asset_id:typeof data.asset_id==="string"?data.asset_id:"",searchedAt:data.searched_at||new Date().toISOString()}};
 }
 const VIDEO_SEARCH_MAX_PER_CHAT=2000;
 function countConversationVideos(conversation){
  return (conversation?.messages||[]).reduce((total,message)=>{
   if(message.role!=="media_search"||message.media?.kind!=="video")return total;
   const media=message.media||{};
   const pages=Array.isArray(media.seen_pages)?new Set(media.seen_pages.map(Number).filter(page=>page>=1)).size:0;
   return total+(pages?pages*50:(Array.isArray(media.results)?media.results.length:0));
  },0);
 }
 async function navigateMediaSearchPage(item,page,button){
  const media=item.media||{},kind=media.kind||"video";
  const conversation=chats.find(chat=>Array.isArray(chat.messages)&&chat.messages.includes(item));
  if(!conversation){notify("The source conversation no longer exists.");return}
  const seenPages=new Set(Array.isArray(media.seen_pages)?media.seen_pages.map(Number):[Number(media.page)||1]);
  if(kind==="video"&&!seenPages.has(page)&&countConversationVideos(conversation)>=VIDEO_SEARCH_MAX_PER_CHAT){
   notify("This conversation reached its 2,000-video limit. Start a new conversation to search for more.");return;
  }
  if(button){button.disabled=true;button.textContent="Loading…"}
  try{
   const params=new URLSearchParams({q:String(media.query||""),type:kind,page:String(page)});
   const response=await fetch("/api/media-search?"+params.toString(),{cache:"no-store"});
   const data=await response.json();
   if(!response.ok)throw new Error(data.error||("Media search failed with HTTP "+response.status));
   const results=Array.isArray(data.results)?data.results:[];
   const updatedSeenPages=new Set(seenPages);if(kind==="video")updatedSeenPages.add(Number(data.page)||page);
   item.media={...media,provider:data.provider||media.provider||"SIFO media search",results,page:Number(data.page)||page,has_more:Boolean(data.has_more),seen_pages:kind==="video"?Array.from(updatedSeenPages):media.seen_pages||[],searchedAt:data.searched_at||new Date().toISOString()};
   save();
   if(active===conversation.id)render();
  }catch(error){notify("Could not load media page: "+String(error.message||error))}
  finally{if(button){button.disabled=false;button.textContent=page<Number(media.page||1)?"← Prev":"Next →"}}
 }
 function safeLocalMediaPath(value,kind){
  if(typeof value!=="string")return "";
  const pattern=kind==="archive"?/^\/api\/media-search\/[0-9a-f-]{36}\/archive$/:/^\/api\/media-search\/[0-9a-f-]{36}\/images\/photo-[0-9]{5}\.(?:jpg|png|gif|webp|avif|bmp|tif)$/;
  return pattern.test(value)?value:"";
 }
 function safeMediaEmbed(platform,value){
  const parsed=safeExternalUrl(value);if(!parsed)return null;
  const path=parsed.pathname;
  if(platform==="YouTube"&&parsed.hostname==="www.youtube-nocookie.com"&&/^\/embed\/[A-Za-z0-9_-]{11}$/.test(path))return parsed;
  if(platform==="Bilibili"&&parsed.hostname==="player.bilibili.com"&&path==="/player.html"){
   const bvid=parsed.searchParams.get("bvid")||"",aid=parsed.searchParams.get("aid")||"",episode=parsed.searchParams.get("episodeId")||"";
   return (/^BV[0-9A-Za-z]{10}$/i.test(bvid)||/^\d{1,14}$/.test(aid)||/^\d{1,14}$/.test(episode))?parsed:null;
  }
  if(platform==="Odysee"&&parsed.hostname==="odysee.com"&&/^\/\$\/embed\/[A-Za-z0-9_:@./-]{1,500}$/.test(path))return parsed;
  if(platform==="PeerTube"&&/^\/videos\/embed\/(?:[0-9a-f-]{36}|[A-Za-z0-9_-]{22})\/?$/i.test(path)){
   const host=parsed.hostname.toLowerCase();
   if(!host.includes(".")||host==="localhost"||host.endsWith(".local")||host.endsWith(".internal")||/^\d{1,3}(?:\.\d{1,3}){3}$/.test(host))return null;
   return parsed;
  }
  if(platform==="Vimeo"&&parsed.hostname==="player.vimeo.com"&&/^\/video\/[0-9]{6,12}$/.test(path))return parsed;
  if(platform==="Dailymotion"&&parsed.hostname==="www.dailymotion.com"&&/^\/embed\/video\/[A-Za-z0-9]+$/.test(path))return parsed;
  return null;
 }
 function renderMediaSearchMessage(item){
  const media=item.media||{},kind=["image","video","audio"].includes(media.kind)?media.kind:"image";
  const results=Array.isArray(media.results)?media.results:[];
  const row=document.createElement("article");row.className="msg web-chat-msg media-search-msg";
  const avatar=document.createElement("div");avatar.className="avatar";avatar.textContent=kind==="image"?"▧":kind==="video"?"▶":"♫";
  const body=document.createElement("div");body.className="web-chat-body";
  const top=document.createElement("div");top.className="web-chat-topline";
  const label=document.createElement("span");label.className="web-chat-label";
  label.textContent=kind.toUpperCase()+" SEARCH · INDEPENDENT · NOT SENT TO AI";
  const count=document.createElement("span");count.className="web-chat-count";
  count.textContent=(kind==="image"?(Number(media.image_count)||results.length):results.length)+" results";
  top.append(label,count);
  const query=document.createElement("h3");query.className="web-chat-query";query.textContent=String(media.query||"Media search");
  const stamp=media.searchedAt?new Date(media.searchedAt):null;
  const mediaPage=Number(media.page)||1;
  const imagePageSize=24;
  const imagePages=Math.max(1,Math.ceil(results.length/imagePageSize));
  const imagePage=Math.min(imagePages,Math.max(1,Number(media.view_page)||1));
  const meta=document.createElement("p");meta.className="web-chat-meta";
  meta.textContent=String(media.provider||"SIFO media search")+" · Page "+(kind==="image"?imagePage:mediaPage)+(stamp&&!Number.isNaN(stamp.getTime())?" · "+stamp.toLocaleString():"");
  const grid=document.createElement("div");grid.className="media-grid "+kind;
  const visibleResults=kind==="image"?results.slice((imagePage-1)*imagePageSize,imagePage*imagePageSize):results;
  visibleResults.forEach(result=>{
   if(!result||typeof result!=="object")return;
   const card=document.createElement("article");card.className="media-card";
   if(kind==="image"){
    const imagePath=safeLocalMediaPath(result.image_url||result.thumbnail,"image");
    const pageUrl=safeExternalUrl(result.url);
    if(!imagePath||!pageUrl)return;
    const link=document.createElement("a");link.className="media-thumb-link";link.href=pageUrl.href;link.target="_blank";link.rel="noopener noreferrer";
    const image=document.createElement("img");image.className="media-thumb";image.src=imagePath;image.alt=String(result.title||"Web image");image.loading="lazy";image.referrerPolicy="same-origin";link.append(image);
    const info=document.createElement("div");info.className="media-info";
    const title=document.createElement("a");title.className="media-title";title.href=pageUrl.href;title.target="_blank";title.rel="noopener noreferrer";title.textContent=String(result.title||"Open image source");
    const source=document.createElement("div");source.className="media-source";source.textContent=String(result.source||result.domain||pageUrl.hostname);
    info.append(title,source);
    const saveSource=document.createElement("button");saveSource.type="button";saveSource.className="knowledge-save";saveSource.textContent=result.sifoMemorySaved?"Saved to review queue":"Save source metadata";saveSource.disabled=Boolean(result.sifoMemorySaved);
    saveSource.onclick=()=>saveKnowledgeSource(result,kind,{provider:media.provider,query:media.query},saveSource);
    info.append(saveSource);card.append(link,info);
   }else{
    const platform=String(result.platform||result.source||"");
    const embed=safeMediaEmbed(platform,result.embed_url);
    const pageUrl=safeExternalUrl(result.url);
    if(!embed||!pageUrl)return;
    const preview=document.createElement("div");preview.className="media-video-preview";
    const poster=safeExternalUrl(result.thumbnail);
    if(poster){const image=document.createElement("img");image.className="media-thumb";image.src=poster.href;image.alt=String(result.title||platform+" thumbnail");image.loading="lazy";image.referrerPolicy="no-referrer";preview.append(image)}
    const play=document.createElement("button");play.type="button";play.className="media-play";play.textContent="▶";
    play.setAttribute("aria-label","Play "+String(result.title||platform+" media"));
    play.onclick=()=>{
     const frame=document.createElement("iframe");frame.className="media-player";frame.src=embed.href;frame.title=String(result.title||platform+" media player");frame.loading="eager";frame.referrerPolicy="strict-origin-when-cross-origin";
     frame.allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";frame.allowFullscreen=true;
     frame.setAttribute("sandbox","allow-scripts allow-same-origin allow-presentation");
     preview.replaceChildren(frame);
    };
    preview.append(play);
    const info=document.createElement("div");info.className="media-info";
    const title=document.createElement("a");title.className="media-title";title.href=pageUrl.href;title.target="_blank";title.rel="noopener noreferrer";title.textContent=String(result.title||"Open "+platform);
    const source=document.createElement("div");source.className="media-source";source.textContent=platform+(result.duration?" · "+String(result.duration):"");
    const open=document.createElement("a");open.className="media-open";open.href=pageUrl.href;open.target="_blank";open.rel="noopener noreferrer";open.textContent="Open on "+platform+" ↗";
    info.append(title,source,open);
    if(result.snippet){const snippet=document.createElement("p");snippet.className="media-snippet";snippet.textContent=String(result.snippet);info.append(snippet)}
    const saveSource=document.createElement("button");saveSource.type="button";saveSource.className="knowledge-save";saveSource.textContent=result.sifoMemorySaved?"Saved to review queue":"Save source metadata";saveSource.disabled=Boolean(result.sifoMemorySaved);
    saveSource.onclick=()=>saveKnowledgeSource(result,kind,{provider:media.provider,query:media.query},saveSource);
    info.append(saveSource);card.append(preview,info);
   }
   grid.append(card);
  });
  if(!grid.children.length){const empty=document.createElement("div");empty.className="web-chat-result";empty.textContent="No usable media results were returned. Try a more specific search.";grid.append(empty)}
  body.append(top,query,meta,grid);
  if(kind==="image"&&media.archive_url){
   const archive=safeLocalMediaPath(media.archive_url,"archive");
   if(archive){
    const download=document.createElement("a");download.className="media-download";download.href=archive;download.download="SIFO-photos.7z";
    download.textContent="↓ Download all "+(Number(media.image_count)||results.length)+" photos · verified 7Z archive";
    body.append(download);
    const archiveMeta=document.createElement("div");archiveMeta.className="media-archive-meta";
    archiveMeta.textContent="Original image files plus sources.txt. Archive integrity was checked before publication.";
    body.append(archiveMeta);
   }
  }
  const conversation=chats.find(chat=>chat.id===(item.conversationId||active));
  const remainingVideos=VIDEO_SEARCH_MAX_PER_CHAT-countConversationVideos(conversation);
  const canPaginate=kind==="image"?imagePages>1:(mediaPage>1||media.has_more);
  if(canPaginate){
   const pagination=document.createElement("div");pagination.className="search-pagination";
   const previous=document.createElement("button");previous.type="button";previous.className="search-page-button";previous.textContent="← Prev";
   previous.disabled=kind==="image"?imagePage<=1:mediaPage<=1;
   previous.onclick=()=>{
    if(kind==="image"){media.view_page=imagePage-1;save();render()}
    else navigateMediaSearchPage(item,mediaPage-1,previous);
   };
   const status=document.createElement("span");status.className="search-page-status";
   status.textContent="Page "+(kind==="image"?imagePage:mediaPage)+(kind==="image"?" / "+imagePages:"");
   const next=document.createElement("button");next.type="button";next.className="search-page-button";next.textContent="Next →";
   next.disabled=kind==="image"?imagePage>=imagePages:!media.has_more||(kind==="video"&&remainingVideos<=0);
   next.onclick=()=>{
    if(kind==="image"){media.view_page=imagePage+1;save();render()}
    else navigateMediaSearchPage(item,mediaPage+1,next);
   };
   pagination.append(previous,status,next);body.append(pagination);
  }
  if(kind==="video"&&remainingVideos<=0&&media.has_more){
   const limit=document.createElement("div");limit.className="media-archive-meta";
   limit.textContent="This conversation has reached its 2,000-video limit. Start a new chat to search for more.";
   body.append(limit);
  }
  const note=document.createElement("div");note.className="web-chat-footer";
  note.textContent=kind==="image"
   ?"201 downloaded, deduplicated image files and their source manifest are stored in a temporary media cache; these are excluded from AI prompts."
   :"Media results are saved in this chat and are excluded from AI prompts.";
  body.append(note);row.append(avatar,body);return row;
 }

 function fileSize(bytes){if(bytes<1024)return bytes+" B";if(bytes<1024*1024)return (bytes/1024).toFixed(1)+" KB";return (bytes/1024/1024).toFixed(1)+" MB"}
 function queueFiles(fileList){
  const incoming=Array.from(fileList||[]);
  const allowed=new Set("pdf docx odt rtf txt md markdown csv tsv xlsx pptx json jsonl xml yaml yml toml ini cfg log py pyw js jsx ts tsx html htm css sql sh bash c h cpp hpp rs go java kt swift rb php png jpg jpeg webp gif mp3 wav flac m4a ogg mp4 mkv webm mov".split(" "));
  for(const file of incoming){
   const ext=(file.name.split(".").pop()||"").toLowerCase();
   if(!allowed.has(ext)){notify("Unsupported file type: "+file.name);continue}
   if(!file.size){notify("Empty files cannot be attached: "+file.name);continue}
   if(pendingFiles.length>=8){notify("Attach up to 8 files per message.");break}
   if(pendingFiles.some(x=>x.name===file.name&&x.size===file.size&&x.lastModified===file.lastModified))continue;
   pendingFiles.push(file);
  }
  renderPendingFiles();
 }
 function renderPendingFiles(){
  const tray=$("pendingFiles");tray.innerHTML="";tray.hidden=!pendingFiles.length;
  pendingFiles.forEach((file,index)=>{
   const chip=document.createElement("div");chip.className="file-chip";
   const icon=document.createElement("span");icon.textContent="📎";
   const name=document.createElement("span");name.className="file-chip-name";name.textContent=file.name;name.title=file.name;
   const size=document.createElement("span");size.className="file-chip-meta";size.textContent=fileSize(file.size);
   const remove=document.createElement("button");remove.type="button";remove.className="file-chip-remove";remove.textContent="×";remove.setAttribute("aria-label","Remove "+file.name);
   remove.onclick=()=>{pendingFiles.splice(index,1);renderPendingFiles()};
   chip.append(icon,name,size,remove);tray.append(chip);
  });
  $("attachHint").textContent=pendingFiles.length?pendingFiles.length+" file(s) ready to upload · Stored by SIFO when you send":"PDF, documents, images, audio and video · no fixed file-size cap";
 }
 async function uploadPendingFiles(conversationId,files){
  const form=new FormData();form.append("conversation_id",conversationId);
  files.forEach(file=>form.append("files",file,file.name));
  const response=await fetch("/api/attachments",{method:"POST",body:form});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||("Upload failed with HTTP "+response.status));
  if(!Array.isArray(data.attachments)||data.attachments.length!==files.length)throw new Error("SIFO returned an incomplete upload result.");
  return data.attachments;
 }
 function renderAttachmentCards(attachments,conversationId){
  const wrap=document.createElement("div");wrap.className="message-attachments";
  (attachments||[]).forEach(file=>{
   const card=document.createElement("div");card.className="message-attachment";
   const head=document.createElement("div");head.className="message-attachment-head";
   const icon=document.createElement("span");icon.textContent=({document:"📄",spreadsheet:"▦",presentation:"▤",image:"▧",audio:"♫",video:"▶",text:"</>"}[file.category]||"📎");
   const link=document.createElement("a");link.className="message-attachment-link";link.textContent=file.filename||"Attached file";link.href="/api/attachments/"+encodeURIComponent(file.id)+"?conversation_id="+encodeURIComponent(conversationId);link.download=file.filename||"attachment";
   const meta=document.createElement("span");meta.className="file-chip-meta";meta.textContent=fileSize(Number(file.size_bytes)||0);
   const remove=document.createElement("button");remove.type="button";remove.className="message-attachment-delete";remove.textContent="Delete";
   remove.onclick=async()=>{
    remove.disabled=true;
    try{
     const url="/api/attachments/"+encodeURIComponent(file.id)+"?conversation_id="+encodeURIComponent(conversationId);
     const response=await fetch(url,{method:"DELETE"});const result=await response.json();
     if(!response.ok)throw new Error(result.error||"Could not delete attachment.");
     const conversation=chats.find(x=>x.id===conversationId);
     if(conversation)conversation.messages.forEach(message=>{if(Array.isArray(message.attachments))message.attachments=message.attachments.filter(item=>item.id!==file.id)});
     save();render();notify("Attachment and its stored content were deleted.");
    }catch(error){notify(String(error.message||error));remove.disabled=false}
   };
   head.append(icon,link,meta,remove);card.append(head);
   const note=document.createElement("div");note.className="message-attachment-note";note.textContent=file.extraction_status==="ready"?"Text extracted locally · "+(Number(file.extracted_characters)||0).toLocaleString()+" characters":String(file.extraction_note||"Stored locally; processing depends on file type.");
   card.append(note);
   if(["image","audio","video"].includes(file.category)){
    const preview=document.createElement(file.category==="image"?"img":file.category);
    preview.className="message-attachment-preview";
    const base="/api/attachments/"+encodeURIComponent(file.id)+"?conversation_id="+encodeURIComponent(conversationId)+"&view=1";
    preview.src=base;
    if(file.category==="image"){preview.alt=file.filename||"Uploaded image";preview.loading="lazy"}
    else{preview.controls=true;preview.preload="metadata"}
    card.append(preview);
   }
   wrap.append(card);
  });
  return wrap;
 }
 function render(){renderHistory();setBusyUI(busy);const c=current(),w=$("welcome"),m=$("messages");$("aiStatus").hidden=!activityConversationId||activityConversationId!==active||(!runtimeStatusAcknowledged&&busy&&busyLabel!=="SEARCH");m.dataset.conversationId=c?c.id:"";$("topTitle").textContent=c?title(c):"SIFO Assistant";if(!c||!c.messages||!c.messages.length){w.hidden=false;m.hidden=true;m.replaceChildren();if(!busy)updateGeneratedCharacterMetric("");return}w.hidden=true;m.hidden=false;m.innerHTML="";
  c.messages.forEach((x,index)=>{if(x.role==="web_search"){m.append(renderWebSearchMessage(x));return}if(x.role==="web_page"){m.append(renderWebPageMessage(x));return}if(x.role==="media_search"){x.conversationId=c.id;m.append(renderMediaSearchMessage(x));return}const row=document.createElement("article");row.className="msg "+(x.role==="assistant"?"assistant":"user");row.dataset.messageIndex=String(index);if(x.streamId)row.dataset.messageId=String(x.streamId);const av=document.createElement("div");av.className="avatar";av.textContent=x.role==="assistant"?"S":"U";const body=document.createElement("div");body.className="body";const who=document.createElement("div");who.className="who";who.textContent=x.role==="assistant"?"SIFO":"YOU";const txt=document.createElement("div");txt.className="text";if(x.streaming){txt.classList.add("stream-live");if(x.content)txt.textContent=x.content;else txt.innerHTML='<span class="typing">● ● ●</span>'}else txt.innerHTML=md(x.content,x.answerOrchestration);body.append(who,txt);let charCount=null;if(x.role==="assistant"){charCount=document.createElement("div");charCount.className="message-char-count";charCount.setAttribute("aria-label","Jumlah karakter yang terlihat pada jawaban SIFO");body.append(charCount)}if(x.answerOrchestration&&x.answerOrchestration.label){
    const strategy=document.createElement("div");strategy.className="answer-strategy-note";
    strategy.textContent="Answer strategy · "+String(x.answerOrchestration.label);
    if(x.answerOrchestration.scenario_id)strategy.textContent+=" · scenario "+String(x.answerOrchestration.scenario_id);
    if(x.answerOrchestration.follow_up)strategy.textContent+=" · follow-up context";
    body.append(strategy);
   }if(Array.isArray(x.memorySources)&&x.memorySources.length){
    const note=document.createElement("div");note.className="memory-source-note";
    const lead=document.createElement("span");lead.textContent="Saved knowledge used ("+x.memorySources.length+"): ";note.append(lead);
    x.memorySources.forEach((source,index)=>{
     if(index)note.append(document.createTextNode(" · "));
     const label=String(source.title||source.source_type||"Saved record");
     let safeUrl="";
     try{
      const parsed=new URL(String(source.url||""));
      if(["http:","https:"].includes(parsed.protocol)&&!parsed.username&&!parsed.password)safeUrl=parsed.href;
     }catch{}
     if(safeUrl){
      const link=document.createElement("a");link.href=safeUrl;link.target="_blank";link.rel="noopener noreferrer";
      link.textContent=label;note.append(link);
     }else note.append(document.createTextNode(label));
    });
    body.append(note);
   }if(x.coordinator&&x.coordinator.decision){
    const research=document.createElement("div");research.className="answer-strategy-note";
    const decision=String(x.coordinator.decision).replace(/_/g," ");
    const evidence=String(x.coordinator.evidence_status||"not assessed").replace(/_/g," ");
    research.textContent="Coordinator · "+decision+" · evidence "+evidence;
    if(x.coordinator.scenario_id)research.textContent+=" · scenario "+String(x.coordinator.scenario_id);
    const stepLabels={
     question_routing:"route",local_memory_retrieval:"local",evidence_assessment:"assess",
     web_search:"web",bounded_page_extraction:"pages",evidence_assembly:"assemble",
     native_inference:"infer"
    };
    const planSteps=Array.isArray(x.coordinator.plan_steps)?x.coordinator.plan_steps:[];
    if(planSteps.length){
     research.textContent+=" · plan "+planSteps.map(step=>stepLabels[step.step]||String(step.step||"step")).join(" → ");
    }
    if(x.coordinator.search_error)research.textContent+=" · search unavailable";
    body.append(research);
   }if(x.role==="assistant"&&x.answerVerification){
    const check=x.answerVerification;
    const note=document.createElement("div");note.className="answer-strategy-note";
    if(check.status==="passed"){
     note.textContent="Citation integrity check · cited source IDs and linked URLs match retrieved evidence; factual truth is not certified.";
    }else if(check.status==="no_references"){
     note.textContent="No citations included · retrieved references were not checked against claims; factual truth is not certified.";
    }else if(check.status==="review_required"){
     const issues=[];
     if(Array.isArray(check.invalid_source_ids)&&check.invalid_source_ids.length)issues.push("unknown IDs "+check.invalid_source_ids.join(", "));
     if(Array.isArray(check.unmatched_markdown_urls)&&check.unmatched_markdown_urls.length)issues.push("links not in evidence "+check.unmatched_markdown_urls.length);
     note.textContent="Citation integrity needs review"+(issues.length?" · "+issues.join("; "):"");
    }else{
     note.textContent="Citation integrity · "+String(check.status||"not checked").replace(/_/g," ");
    }
    body.append(note);
   }if(Array.isArray(x.webSources)&&x.webSources.length){
    const note=document.createElement("div");note.className="memory-source-note";
    const lead=document.createElement("span");lead.textContent="Web research sources ("+x.webSources.length+"): ";note.append(lead);
    x.webSources.forEach((source,index)=>{
     if(index)note.append(document.createTextNode(" · "));
     const label=String(source.title||source.domain||"Web source");
     let safeUrl="";
     try{
      const parsed=new URL(String(source.url||""));
      if(["http:","https:"].includes(parsed.protocol)&&!parsed.username&&!parsed.password)safeUrl=parsed.href;
     }catch{}
     if(safeUrl){
      const link=document.createElement("a");link.href=safeUrl;link.target="_blank";link.rel="noopener noreferrer";
      link.textContent=label;note.append(link);
     }else note.append(document.createTextNode(label));
    });
    body.append(note);
   }if(x.role==="assistant"&&x.answerOrchestration&&x.answerOrchestration.route_id&&!x.streaming){
    const feedback=document.createElement("div");feedback.className="answer-feedback";
    if(x.answerFeedback){
     feedback.textContent=x.answerFeedback==="helpful"?"Feedback saved · helpful":"Feedback saved · needs improvement";
    }else{
     const label=document.createElement("span");label.textContent="Was this answer useful?";feedback.append(label);
     const helpful=document.createElement("button");helpful.type="button";helpful.textContent="Helpful";
     const needsWork=document.createElement("button");needsWork.type="button";needsWork.textContent="Needs improvement";
     const submitFeedback=async(outcome,tag="other")=>{
      helpful.disabled=true;needsWork.disabled=true;
      try{
       const response=await fetch("/api/answer-orchestration/feedback",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({route_id:x.answerOrchestration.route_id,outcome,tag})
       });
       const data=await response.json();
       if(!response.ok)throw new Error(data.error||"Feedback could not be saved");
       x.answerFeedback=outcome;save();await refreshAnswerOrchestrationStats();render();
      }catch(error){
       helpful.disabled=false;needsWork.disabled=false;
       notify(String(error.message||error));
      }
     };
     helpful.onclick=()=>submitFeedback("helpful","other");
     needsWork.onclick=()=>{
      let reason=feedback.querySelector("select");
      if(!reason){
       reason=document.createElement("select");reason.className="answer-feedback-reason";
       [
        ["accuracy","Accuracy"],["sources","Sources"],["relevance","Relevance"],
        ["clarity","Clarity"],["depth","Depth"],["format","Format"],
        ["language","Language"],["other","Other"]
       ].forEach(([value,label])=>{
        const option=document.createElement("option");option.value=value;option.textContent=label;
        reason.append(option);
       });
       feedback.insertBefore(reason,needsWork);
       needsWork.textContent="Send feedback";
       return;
      }
      submitFeedback("needs_work",reason.value);
     };
     feedback.append(helpful,needsWork);
    }
    body.append(feedback);
   }if(Array.isArray(x.attachments)&&x.attachments.length)body.append(renderAttachmentCards(x.attachments,c.id));
   const tools=document.createElement("div");tools.className="msg-tools";const copy=document.createElement("button");copy.className="msg-tool";copy.type="button";copy.textContent="Copy";copy.onclick=()=>copyText(x.content);tools.append(copy);body.append(tools);row.append(av,body);m.append(row);if(charCount)updateMessageCharacterCount(txt,charCount)
  });
  if(busy&&activeRequestConversationId===c.id&&!c.messages.some(x=>x.streaming)){const row=document.createElement("div");row.className="msg assistant";row.innerHTML='<div class="avatar">S</div><div class="body"><div class="who">'+esc(busyLabel)+'</div><div class="typing">● ● ●</div></div>';m.append(row)}if(!busy){const assistantTexts=m.querySelectorAll(".msg.assistant .text");const latest=assistantTexts.length?assistantTexts[assistantTexts.length-1]:null;updateGeneratedCharacterMetric(latest?String(latest.innerText||latest.textContent||""):"")}scrollToLatest()
 }
 function fresh(){const previousRequestActive=busy;const c={id:id(),messages:[],createdAt:new Date().toISOString(),hidden:false};chats.unshift(c);active=c.id;showHidden=false;activityConversationId=null;$("prompt").value="";resize();pendingFiles=[];$("fileInput").value="";renderPendingFiles();$("topTitle").textContent="New conversation";$("aiStatus").hidden=true;const messages=$("messages");messages.replaceChildren();messages.dataset.conversationId=c.id;messages.hidden=true;$("welcome").hidden=false;updateGeneratedCharacterMetric("");save();render();$("prompt").focus();if(previousRequestActive)notify("New chat opened. Messages here are queued separately from the active conversation.");return c}
 function hideChat(chatId){const c=chats.find(x=>x.id===chatId);if(!c)return;c.hidden=true;c.hiddenAt=new Date().toISOString();if(active===chatId)active=null;save();render();notify("Chat hidden. Its messages are still saved.")}
 function restoreChat(chatId){const c=chats.find(x=>x.id===chatId);if(!c)return;c.hidden=false;delete c.hiddenAt;showHidden=false;active=chatId;save();render();notify("Conversation restored.")}
 function resize(){const t=$("prompt");t.style.height="auto";t.style.height=Math.min(t.scrollHeight,170)+"px"}
 async function copyText(value){try{await navigator.clipboard.writeText(value);notify("Text copied.")}catch{notify("Clipboard access is not available in this browser.")}}
 function exportChats(){const payload={format:"sifo-chat-backup-v1",exportedAt:new Date().toISOString(),conversations:chats};const blob=new Blob([JSON.stringify(payload,null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="sifo-chat-backup-"+new Date().toISOString().slice(0,10)+".json";document.body.append(a);a.click();a.remove();URL.revokeObjectURL(url);notify("All conversations exported successfully.")}
 function openSettings(){ $("settings").classList.add("open");$("settingsBackdrop").classList.add("open")}
 function closeSettings(){ $("settings").classList.remove("open");$("settingsBackdrop").classList.remove("open")}
 async function readChatStream(response,onText){
  if(!response.ok){
   let detail="HTTP "+response.status;
   try{const data=await response.json();if(data.error)detail=data.error}catch{}
   throw new Error(detail);
  }
  const reader=response.body&&response.body.getReader?response.body.getReader():null;
  if(!reader){
   const data=await response.json();
   if(data.error)throw new Error(data.error);
   const answer=data.message&&data.message.content;
   if(typeof answer==="string"&&answer&&typeof onText==="function")onText(answer);
   return data;
  }
  const decoder=new TextDecoder();let buffer="",answer="",terminal=null;
  const consume=line=>{
   if(!line.trim())return;
   const item=JSON.parse(line);
   if(item.error)throw new Error(item.error);
   if(item.sifo&&item.sifo.reset_response===true){answer="";if(typeof onText==="function")onText(answer)}
   const fragment=item.message&&typeof item.message.content==="string"?item.message.content:(typeof item.response==="string"?item.response:"");
   if(fragment){answer+=fragment;if(typeof onText==="function")onText(answer)}
   if(item.done===true)terminal=item;
  };
  while(true){
   const part=await reader.read();
   buffer+=decoder.decode(part.value||new Uint8Array(),{stream:!part.done});
   let boundary;
   while((boundary=buffer.indexOf("\n"))>=0){consume(buffer.slice(0,boundary));buffer=buffer.slice(boundary+1)}
   if(part.done)break;
  }
  if(buffer.trim())consume(buffer);
  if(!terminal)throw new Error("The SIFO stream ended before its completion frame. Check the server log and connection.");
  return {message:{role:"assistant",content:answer},cancelled:Boolean(terminal.cancelled),sifo:terminal.sifo||{}};
 }
 async function refreshMemoryStats(){
   try{
    const response=await fetch("/api/memory",{cache:"no-store"});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"Memory status unavailable");
    const info=data.memory||{};
    $("memoryStats").textContent=(Number(info.records)||0)+" saved records · "+(Number(info.by_trust?.unverified)||0)+" awaiting review · "+(info.fts5?"FTS5 search":"SQLite fallback search")+" · local SQLite";
   }catch(error){$("memoryStats").textContent="Memory unavailable: "+String(error.message||error)}
  }
  async function refreshAnswerOrchestrationStats(){
   try{
    const response=await fetch("/api/answer-orchestration",{cache:"no-store"});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"Answer orchestration status unavailable");
    const info=data.answer_orchestration||{};
    const combinations=Number(info.combination_space)||0;
    const formatted=combinations>=1e9?(combinations/1e9).toFixed(1)+"B":combinations.toLocaleString();
    const coordinator=info.coordinator||{};
    const feedbackStats=coordinator.feedback||{};
    const reviewQueue=Array.isArray(coordinator.review_queue)?coordinator.review_queue:[];
    const variationReviewQueue=Array.isArray(coordinator.variation_review_queue)?coordinator.variation_review_queue:[];
    const tags=coordinator.feedback_by_tag||{};
    const tagSummary=Object.entries(tags).sort((a,b)=>Number(b[1])-Number(a[1]))
     .slice(0,4).map(([tag,count])=>tag+" "+Number(count)).join(" · ");
    $("answerOrchestrationStats").textContent=
     (Number(info.intent_families)||0)+" question families · "+
     (Number(info.workflow_blueprints)||0)+" blueprints / "+
     (Number(info.workflow_stages)||0)+" workflow stages · "+
     (Number(info.scenarios_recorded)||0)+" scenarios · "+formatted+
     " theoretical combinations · "+(Number(info.routes_recorded)||0)+
     " routes · "+(Number(coordinator.web_search_attempted)||0)+
     " web searches · "+(Number(coordinator.web_pages_read)||0)+
     " pages read · avg "+(Number(coordinator.average_latency_ms)||0)+
     " ms / p95 "+(Number(coordinator.p95_latency_ms)||0)+
     " ms · avg lexical coverage "+
     Math.round((Number(coordinator.average_evidence_coverage)||0)*100)+"% lexical coverage · "+
     (Number(feedbackStats.needs_work)||0)+" needs-work ratings · catalogue "+
     String(info.catalogue_version||"unknown");
    const reviewPanel=$("answerOrchestrationReview");
    reviewPanel.replaceChildren();
    const reviewTitle=document.createElement("strong");
    reviewTitle.textContent=(reviewQueue.length||variationReviewQueue.length)
     ?"Question families and variations flagged for human review"
     :"No question family or variation currently meets the review threshold";
    reviewPanel.append(reviewTitle);
    if(reviewQueue.length){
     reviewQueue.forEach(item=>{
      const line=document.createElement("div");line.className="answer-review-item";
      const rate=item.helpful_rate===null||item.helpful_rate===undefined
       ?"not rated":Math.round(Number(item.helpful_rate)*100)+"% helpful";
      line.textContent=String(item.intent||"unknown")+" · "+Number(item.needs_work||0)+
       "/"+Number(item.rated||0)+" needs work · "+rate;
      reviewPanel.append(line);
     });
    }
    if(variationReviewQueue.length){
     const variationTitle=document.createElement("strong");
     variationTitle.textContent="Variation combinations to evaluate";
     variationTitle.className="answer-review-subtitle";
     reviewPanel.append(variationTitle);
     variationReviewQueue.forEach(item=>{
      const line=document.createElement("div");line.className="answer-review-item";
      const rate=item.helpful_rate===null||item.helpful_rate===undefined
       ?"not rated":Math.round(Number(item.helpful_rate)*100)+"% helpful";
      line.textContent=String(item.axis||"axis")+" = "+String(item.value||"value")+
       " · "+Number(item.needs_work||0)+"/"+Number(item.rated||0)+" needs work · "+rate;
      reviewPanel.append(line);
     });
    }
    if(tagSummary){
     const reasonLine=document.createElement("div");reasonLine.className="answer-review-item";
     reasonLine.textContent="Feedback reasons · "+tagSummary;
     reviewPanel.append(reasonLine);
    }
   }catch(error){
    $("answerOrchestrationStats").textContent="Answer orchestration unavailable: "+String(error.message||error);
   }
  }
  async function rememberCurrentConversation(){
   const conversation=current();
   if(!conversation){notify("There is no active conversation to save.");return}
   const messages=(conversation.messages||[]).filter(message=>
    ["user","assistant"].includes(message.role)&&!message.directSearch&&!message.streaming&&String(message.content||"").trim()
   ).map(message=>({role:message.role,content:String(message.content).slice(0,200000)}));
   if(!messages.length){notify("No readable chat messages are available to save.");return}
   const attachmentIds=$("includeMemoryAttachments").checked
    ? [...new Set((conversation.messages||[]).flatMap(message=>
       Array.isArray(message.attachments)?message.attachments.map(file=>file.id):[]
      ).filter(value=>typeof value==="string"))].slice(0,12):[];
   const button=$("rememberChat");button.disabled=true;button.textContent="Saving approved knowledge…";
   try{
    const response=await fetch("/api/memory/remember",{
     method:"POST",headers:{"Content-Type":"application/json"},
     body:JSON.stringify({
      approved:true,conversation_id:conversation.id,title:title(conversation),
      messages,include_attachments:$("includeMemoryAttachments").checked,
      attachment_ids:attachmentIds
     })
    });
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"Knowledge save failed");
    const total=(Number(data.saved)||0)+(Number(data.attachments_saved)||0);
    notify("Saved "+total+" new records; "+(Number(data.duplicates)||0)+" duplicates skipped.");
    await refreshMemoryStats();
   }catch(error){notify("Could not save knowledge: "+String(error.message||error))}
   finally{button.disabled=false;button.textContent="＋ Save this conversation to shared memory"}
  }
    function sourceMemoryPayload(source,kind,context={}){
   return {
    kind,url:String(source.url||""),title:String(source.title||source.name||""),
    snippet:String(source.snippet||source.description||""),
    content:kind==="web_page"?String(source.content||""):"",
    provider:String(context.provider||""),query:String(context.query||""),
    published_at:String(source.date||source.published_at||""),
    source:String(source.source||source.domain||""),
    platform:String(source.platform||""),duration:String(source.duration||"")
   };
  }
  async function sendKnowledgeSources(items,conversationId){
   const response=await fetch("/api/memory/ingest",{
    method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({approved:true,conversation_id:conversationId||null,items})
   });
   const data=await response.json();
   if(!response.ok)throw new Error(data.error||"Source ingestion failed");
   return data;
  }
  async function saveKnowledgeSource(source,kind,context,button){
   const targetConversationId=active;
   if(source.sifoMemorySaved){if(button){button.disabled=true;button.textContent="Saved to review queue"}return}
   const item=sourceMemoryPayload(source,kind,context);
   if(!item.url){notify("This result has no usable source URL.");return}
   if(button){button.disabled=true;button.textContent="Saving…"}
   try{
    await sendKnowledgeSources([item],targetConversationId);
    source.sifoMemorySaved=true;save();
    if(button){button.disabled=true;button.textContent="Saved to review queue"}
    notify("Source saved as unverified knowledge. Review it before trusted retrieval.");
    await refreshMemoryStats();
   }catch(error){
    if(button){button.disabled=false;button.textContent="Save to SIFO memory"}
    notify("Could not save source: "+String(error.message||error));
   }
  }
  async function autoSaveSearchResults(item){
   if(prefs.autoSaveSearchSources!==true)return;
   const isWeb=item.role==="web_search",search=isWeb?(item.search||{}):(item.media||{});
   const results=Array.isArray(search.results)?search.results:[];
   const kind=isWeb?(search.source==="wikipedia"?"wikipedia":(search.type==="news"?"news":"web")):String(search.kind||"");
   const candidates=results.filter(result=>{
    if(!result||result.sifoMemorySaved||typeof result.url!=="string")return false;
    try{const url=new URL(result.url);return ["http:","https:"].includes(url.protocol)&&!url.username&&!url.password}
    catch{return false}
   }).slice(0,50);
   if(!candidates.length)return;
   const payload=candidates.map(result=>sourceMemoryPayload(result,kind,{provider:search.provider,query:search.query}));
   try{
    await sendKnowledgeSources(payload,item.conversationId||active);
    candidates.forEach(result=>{result.sifoMemorySaved=true});
    save();
    notify("Auto-saved "+candidates.length+" source(s) to the review queue.");
    await refreshMemoryStats();
   }catch(error){notify("Search results remain in chat; auto-save failed: "+String(error.message||error))}
  }
  async function autoSaveConversation(conversation){
   const messages=(conversation.messages||[]).filter(message=>
    ["user","assistant"].includes(message.role)&&!message.directSearch&&!message.streaming&&String(message.content||"").trim()
   ).map(message=>({role:message.role,content:String(message.content).slice(0,200000)}));
   if(!messages.length)return;
   const includeAttachments=$("includeMemoryAttachments").checked;
   const attachmentIds=includeAttachments
    ? [...new Set((conversation.messages||[]).flatMap(message=>
       Array.isArray(message.attachments)?message.attachments.map(file=>file.id):[]
      ).filter(value=>typeof value==="string"))].slice(0,12):[];
   try{
    const response=await fetch("/api/memory/remember",{
     method:"POST",headers:{"Content-Type":"application/json"},
     body:JSON.stringify({approved:true,conversation_id:conversation.id,title:title(conversation),messages,include_attachments:includeAttachments,attachment_ids:attachmentIds})
    });
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"Chat memory save failed");
    notify("Auto-saved completed chat text to the unreviewed knowledge queue.");
    await refreshMemoryStats();
   }catch(error){notify("Chat remains available locally; auto-save failed: "+String(error.message||error))}
  }
 async function searchMemory(){
   const query=$("memoryQuery").value.trim(),container=$("memoryResults");
   container.replaceChildren();
   if(!query){container.textContent="Enter a search phrase.";return}
   container.textContent="Searching local memory…";
   try{
    const response=await fetch("/api/memory/search?"+new URLSearchParams({q:query,limit:"8"}),{cache:"no-store"});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"Memory search failed");
    container.replaceChildren();
    if(!data.results.length){container.textContent="No matching saved knowledge.";return}
    for(const record of data.results){
     const card=document.createElement("article");card.className="memory-result";
     const meta=document.createElement("small");
     meta.textContent="#"+record.id+" · "+record.source_type+" · "+record.trust+" · "+record.created_at;
     const content=document.createElement("p");content.textContent=String(record.content||"").slice(0,1500);
     const review=document.createElement("button");review.type="button";review.textContent="Mark reviewed";
     review.hidden=record.trust==="reviewed";
     review.onclick=async()=>{
      if(!window.confirm("Have you checked this content and approve it for use as reviewed knowledge?"))return;
      review.disabled=true;
      try{
       const result=await fetch("/api/memory/review",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({approved:true,record_id:record.id})});
       const payload=await result.json();if(!result.ok)throw new Error(payload.error||"Review failed");
       notify("Knowledge marked as reviewed.");await searchMemory();await refreshMemoryStats();
      }catch(error){review.disabled=false;notify("Could not review memory: "+String(error.message||error))}
     };
     const remove=document.createElement("button");remove.type="button";remove.textContent="Delete this memory";
     remove.onclick=async()=>{
      if(!window.confirm("Delete this saved knowledge record? This cannot be undone."))return;
      remove.disabled=true;
      try{
       const result=await fetch("/api/memory/forget",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({approved:true,record_id:record.id})});
       const payload=await result.json();if(!result.ok)throw new Error(payload.error||"Delete failed");
       card.remove();notify("Saved knowledge deleted.");await refreshMemoryStats();
      }catch(error){remove.disabled=false;notify("Could not delete memory: "+String(error.message||error))}
     };
     card.append(meta,content,review,remove);container.append(card);
    }
   }catch(error){container.textContent="Memory search failed: "+String(error.message||error)}
  }
  function queueSend(value){
   value=String(value||"").trim();const filesToUpload=pendingFiles.slice();
   if(!value&&!filesToUpload.length)return;
   if(!value)value="Please review the attached file(s) and help me understand them.";
   let c=current();if(!c)c=fresh();
   if(c.hidden){c.hidden=false;delete c.hiddenAt;showHidden=false}
   $("prompt").value="";resize();pendingFiles=[];$("fileInput").value="";renderPendingFiles();
   queuedSends+=1;setBusyUI(busy);
   const run=async()=>{queuedSends=Math.max(0,queuedSends-1);setBusyUI(busy);await send(value,c,filesToUpload)};
   sendQueue=sendQueue.then(run,run).catch(error=>{notify("Queued message failed: "+String(error.message||error));setBusyUI(busy)});
  }
  async function send(value,c,filesToUpload){
  value=String(value||"").trim();filesToUpload=Array.isArray(filesToUpload)?filesToUpload:[];if(!value&&!filesToUpload.length)return;if(!value)value="Please review the attached file(s) and help me understand them.";
  if(!c)return;
  if(c.hidden){c.hidden=false;delete c.hiddenAt;showHidden=false}
  const direct=filesToUpload.length?null:detectDirectSearch(value);
  if(direct?.kind==="video"&&countConversationVideos(c)>=VIDEO_SEARCH_MAX_PER_CHAT){
   notify("This conversation reached its 2,000-video limit. Start a new conversation to search for more.");
   return;
  }
  const userMessage={role:"user",content:value,...(direct?{directSearch:true}:{})};c.messages.push(userMessage);
  save();busy=true;stopRequested=false;stopAccepted=false;busyLabel=direct?"SEARCH":"SIFO";
  activeRequestId=id();activeRequestConversationId=c.id;requestController=new AbortController();const sendController=requestController;const directTimeoutMs=direct?({image:300000,video:90000,audio:90000,web:60000,news:60000}[direct.kind]||60000):0;let directTimedOut=false;const directTimeoutHandle=direct?setTimeout(()=>{directTimedOut=true;sendController.abort()},directTimeoutMs):null;setBusyUI(true);if(direct)startActivity({phase:"searching",detail:"Searching public sources directly. The native AI model is not being called.",backend:"Direct web/media",model:"Search provider",elapsed_seconds:0},false);else startActivity();
  render();
  let liveDraft=null,completedChatTurn=false,activitySummary="";
  try{
   if(filesToUpload.length){
    updateActivity({phase:"preparing",detail:"Uploading and extracting attachments locally in SIFO",backend:"Local SQLite storage",model:"Attachment processing"});
    const uploaded=await uploadPendingFiles(c.id,filesToUpload);
    userMessage.attachments=uploaded;
    pendingFiles=pendingFiles.filter(file=>!filesToUpload.includes(file));
    renderPendingFiles();save();render();
   }
   if(direct){
    const result=await performDirectSearch(direct,sendController.signal);
    if(result.role==="media_search"&&result.media?.kind==="video"){
     const remaining=VIDEO_SEARCH_MAX_PER_CHAT-countConversationVideos(c);
     result.media.results=result.media.results.slice(0,remaining);
     result.media.has_more=Boolean(result.media.has_more)&&remaining>result.media.results.length;
    }
    result.conversationId=c.id;
    c.messages.push(result);completedChatTurn=true;const directResults=result.role==="web_search"?result.search.results:result.media.results;activitySummary=String(directResults.length)+" result(s) · "+String(result.role==="web_search"?result.search.provider:result.media.provider);void autoSaveSearchResults(result);
   }else{
    const requestMessages=c.messages.filter(m=>(m.role==="user"&&!m.directSearch)||m.role==="assistant").map(m=>({role:m.role,content:m.content,...(Array.isArray(m.attachments)&&m.attachments.length?{attachment_ids:m.attachments.map(a=>a.id)}:{})}));
    liveDraft={role:"assistant",content:"",streaming:true,streamId:id()};
    c.messages.push(liveDraft);save();if(active===c.id)render();
    let pendingLiveText="",livePaint=0,lastPaintedText="",lastMetricPaint=0;
    const paintLiveText=(forceMetrics=false)=>{livePaint=0;if(active!==c.id)return;let row=$("messages").querySelector('[data-message-id="'+liveDraft.streamId+'"]');let target=row&&row.querySelector(".text");if(!target){render();row=$("messages").querySelector('[data-message-id="'+liveDraft.streamId+'"]');target=row&&row.querySelector(".text")}if(target){
     target.classList.add("stream-live");
     const currentDomText=target.textContent||"";
     if(currentDomText!==lastPaintedText){
      if(currentDomText!==pendingLiveText)target.replaceChildren(document.createTextNode(pendingLiveText));
     }else if(pendingLiveText.startsWith(lastPaintedText)){
      const delta=pendingLiveText.slice(lastPaintedText.length);
      if(delta){
       if(target.firstChild&&target.firstChild.nodeType===Node.TEXT_NODE)target.firstChild.appendData(delta);
       else target.replaceChildren(document.createTextNode(pendingLiveText));
      }
     }else target.replaceChildren(document.createTextNode(pendingLiveText));
     lastPaintedText=pendingLiveText;
     const now=Date.now();
     if(forceMetrics||now-lastMetricPaint>=250){
      const count=row&&row.querySelector(".message-char-count");
      const visibleText=target.textContent||"";
      const visibleCount=countVisibleCharacters(visibleText);
      if(count)count.textContent="Karakter: "+visibleCount.toLocaleString();
      updateGeneratedCharacterMetric(visibleText);
      lastMetricPaint=now;
     }
     const panel=$("content");panel.scrollTop=panel.scrollHeight;
    }};
    runtimeDispatchStartedAt=Date.now();
    const dispatchedRequestId=activeRequestId;
     const r=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},signal:sendController.signal,body:JSON.stringify({request_id:activeRequestId,conversation_id:c.id,model:MODEL,messages:requestMessages,memory_enabled:prefs.memoryEnabled===true,memory_reviewed_only:prefs.memoryReviewedOnly!==false,auto_web_search:prefs.autoWebSearch!==false,auto_save_search_sources:prefs.autoSaveSearchSources===true,stream:true,options:{temperature:Math.max(0,Math.min(2,Number.isFinite(Number($("temp").value))?Number($("temp").value):0)),repeat_penalty:Math.max(1,Math.min(2,Number.isFinite(Number($("repeatPenalty").value))?Number($("repeatPenalty").value):1.15)),num_ctx:Math.max(1,Math.min(32768,Math.round(Number.isFinite(Number($("contextTokens").value))?Number($("contextTokens").value):4096))),top_p:Math.max(.01,Math.min(1,Number.isFinite(Number($("topP").value))?Number($("topP").value):.95)),num_predict:Math.max(1,Math.min(1024,Number.isFinite(Number($("tokens").value))?Number($("tokens").value):512))}})});
    if(r.ok&&activeRequestId===dispatchedRequestId&&activeRequestConversationId===c.id&&busy){runtimeStatusAcknowledged=true;$("aiStatus").hidden=c.id!==active}
    const data=await readChatStream(r,partial=>{liveDraft.content=partial;pendingLiveText=partial;liveGeneratedText=partial;if(!livePaint)livePaint=requestAnimationFrame(paintLiveText)});
    if(livePaint)cancelAnimationFrame(livePaint);
    paintLiveText(true);
    const answer=data.message&&data.message.content;if(typeof answer!=="string")throw Error("SIFO returned an invalid response");
    liveDraft.streaming=false;liveDraft.content=answer;
     liveDraft.memorySources=Array.isArray(data.sifo?.memory_sources)?data.sifo.memory_sources:[];
     liveDraft.webSources=Array.isArray(data.sifo?.web_sources)?data.sifo.web_sources:[];
     liveDraft.answerOrchestration=data.sifo?.answer_orchestration||null;
     liveDraft.answerVerification=data.sifo?.answer_verification||null;
     liveDraft.coordinator=data.sifo?.coordinator||null;
     if(prefs.autoSaveSearchSources===true&&liveDraft.webSources.length){
      await autoSaveSearchResults({
       role:"web_search",conversationId:c.id,
       search:{
        source:"web",
        type:liveDraft.coordinator?.search_kind==="news"?"news":"web",
        provider:liveDraft.coordinator?.provider||"SIFO automatic research",
        query:value,results:liveDraft.webSources
       }
      });
     }
    if(!answer&&!data.cancelled){const draftIndex=c.messages.indexOf(liveDraft);if(draftIndex>=0)c.messages.splice(draftIndex,1);liveDraft=null}
    if(data.cancelled&&!answer)liveDraft.content="Generation stopped.";
    if(!data.cancelled)completedChatTurn=true;
   }
  }catch(e){
   if(liveDraft){liveDraft.streaming=false;if(!liveDraft.content){const draftIndex=c.messages.indexOf(liveDraft);if(draftIndex>=0)c.messages.splice(draftIndex,1);liveDraft=null}}
   if(runtimeStartupTimedOut){activitySummary="The local runtime did not acknowledge this request within "+Math.round(RUNTIME_STATUS_ACK_TIMEOUT_MS/1000)+" seconds.";c.messages.push({role:"assistant",content:activitySummary+" The request was stopped to avoid an endless startup indicator. Check that the SIFO native server is running, then retry."});}
   else if(direct&&directTimedOut){activitySummary="Search timed out after "+Math.round(directTimeoutMs/1000)+" seconds.";c.messages.push({role:"assistant",content:activitySummary+" The provider did not finish in time; try the search again. The native AI model was not called."});}
   else if((stopRequested&&stopAccepted)||(direct&&e.name==="AbortError"))c.messages.push({role:"assistant",content:direct?"Search stopped at your request.":"Generation stopped at your request."});
   else c.messages.push({role:"assistant",content:(direct?"Search failed: ":"Request failed: ")+String(e.message||e)});
  }
  if(!direct&&completedChatTurn&&prefs.autoSaveChats===true)void autoSaveConversation(c);
  if(directTimeoutHandle)clearTimeout(directTimeoutHandle);save();busy=false;finishActivity(completedChatTurn,activitySummary);busyLabel="SIFO";setBusyUI(false);render();
 }
 $("new").onclick=fresh;$("form").onsubmit=e=>{e.preventDefault();queueSend($("prompt").value)};$("attachButton").onclick=()=>$("fileInput").click();$("fileInput").onchange=e=>{queueFiles(e.target.files);e.target.value=""};$("form").addEventListener("dragover",e=>{e.preventDefault()});$("form").addEventListener("drop",e=>{if(e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files.length){e.preventDefault();queueFiles(e.dataTransfer.files)}});$("stop").onclick=stopGeneration;$("prompt").oninput=resize;$("prompt").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();$("form").requestSubmit()}};
 $("settingsBtn").onclick=openSettings;$("closeSettings").onclick=closeSettings;$("settingsBackdrop").onclick=closeSettings;$("menu").onclick=toggleSidebar;$("mobileOverlay").onclick=closeMobileSidebar;$("export").onclick=exportChats;$("search").oninput=renderHistory;
 $("activeTab").onclick=()=>{showHidden=false;if(current()&&current().hidden)active=null;save();render()};$("hiddenTab").onclick=()=>{showHidden=true;if(current()&&!current().hidden)active=null;save();render()};
 document.querySelectorAll("[data-prompt]").forEach(b=>b.onclick=()=>{$("prompt").value=b.dataset.prompt;$("prompt").focus();resize()});
 $("memoryEnabled").checked=prefs.memoryEnabled!==false;
  $("memoryEnabled").onchange=()=>{prefs.memoryEnabled=$("memoryEnabled").checked;savePrefs();notify(prefs.memoryEnabled?"Saved knowledge will be used when relevant.":"Saved knowledge retrieval is disabled.")};
  $("memoryReviewedOnly").checked=prefs.memoryReviewedOnly!==false;
  $("memoryReviewedOnly").onchange=()=>{prefs.memoryReviewedOnly=$("memoryReviewedOnly").checked;savePrefs();notify(prefs.memoryReviewedOnly?"Only reviewed knowledge will be used.":"Unreviewed knowledge may be used when retrieval is enabled.")};
  $("autoSaveChats").onchange=()=>{prefs.autoSaveChats=$("autoSaveChats").checked;savePrefs();notify(prefs.autoSaveChats?"Completed AI chat turns will be added to the review queue.":"Automatic chat capture is off.")};
  $("autoSaveSearchSources").onchange=()=>{prefs.autoSaveSearchSources=$("autoSaveSearchSources").checked;savePrefs();notify(prefs.autoSaveSearchSources?"Web, Wikipedia and media search summaries will be queued for review.":"Automatic search-source capture is off.")};
  $("rememberChat").onclick=rememberCurrentConversation;$("memorySearchButton").onclick=searchMemory;$("memoryQuery").onkeydown=event=>{if(event.key==="Enter"){event.preventDefault();searchMemory()}};
  $("theme").onchange=()=>{prefs.theme=$("theme").value;applyPrefs();savePrefs()};$("font").onchange=()=>{prefs.font=$("font").value||"system";applyPrefs();savePrefs()};$("fontSize").oninput=()=>{prefs.fontSize=Math.max(13,Math.min(48,Number($("fontSize").value)||15));applyPrefs();savePrefs()};
 document.querySelectorAll(".accent-choice").forEach(b=>b.onclick=()=>{prefs.accent=b.dataset.value;applyPrefs();savePrefs()});
 ["temp","repeatPenalty","contextTokens","topP","tokens"].forEach((key)=>$(key).onchange=()=>{const v=Number($(key).value);if(!Number.isFinite(v))return;if(key==="temp")prefs.temperature=Math.max(0,Math.min(2,v));if(key==="repeatPenalty")prefs.repeatPenalty=Math.max(1,Math.min(2,v));if(key==="contextTokens")prefs.contextTokens=Math.max(1,Math.min(32768,Math.round(v)));if(key==="topP")prefs.topP=Math.max(.01,Math.min(1,v));if(key==="tokens")prefs.tokens=Math.max(1,Math.min(1024,Math.round(v)));applyPrefs();savePrefs()});
 window.addEventListener("resize",scrollToLatest,{passive:true});if(window.visualViewport)window.visualViewport.addEventListener("resize",scrollToLatest,{passive:true});
 try{const parsed=JSON.parse(localStorage.getItem(CHAT_KEY)||"[]");if(Array.isArray(parsed))chats=parsed.map(c=>({...c,hidden:Boolean(c.hidden),messages:Array.isArray(c.messages)?c.messages:[]}))}catch{chats=[]}
 try{const savedActive=localStorage.getItem(ACTIVE_CHAT_KEY);const selected=chats.find(c=>c.id===savedActive&&!c.hidden);active=selected?selected.id:(savedActive===null?(chats.find(c=>!c.hidden)||{}).id||null:null)}catch{active=null}
 try{const stored=JSON.parse(localStorage.getItem(PREF_KEY)||"{}");prefs={...defaults,...(stored&&typeof stored==="object"?stored:{})};if(!stored||stored.generationProfileVersion!==3){if(stored?.temperature===undefined||stored.temperature===.7)prefs.temperature=0;if(stored?.repeatPenalty===undefined)prefs.repeatPenalty=1.15;if(stored?.contextTokens===undefined)prefs.contextTokens=4096;if(!stored||stored.generationProfileVersion!==3){prefs.memoryEnabled=false;prefs.autoWebSearch=false}prefs.generationProfileVersion=3;savePrefs()}}catch{prefs={...defaults}}
 applyPrefs();render();refreshMemoryStats();refreshAnswerOrchestrationStats();loadSystemFonts()
})();
</script>
</body>
</html>'''
