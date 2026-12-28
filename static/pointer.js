'use strict';
/* Settings for Void on the desktop (core/pointer.py). Its window is desktop/pointer, not a web page. */
window.ScreenHelper=(()=>{
  const cfg=()=>S.settings.pointer;
  function tab(){
    const c=cfg();
    if(!c)return '<p>Open Settings on the PC to set up Void.</p>';
    const flag=(key,label,note='')=>`<label class="switch"><input type="checkbox" data-pointer="${key}" ${c[key]?'checked':''}><span>${label}${note?`<small>${note}</small>`:''}</span></label>`;
    const routes=S.state.profiles.filter(p=>p.model),chosen=routes.find(p=>p.id===c.profile)||defaultProfile();
    return `<h3 class="section-title">Void on your screen</h3>
      <p class="muted">Press a key anywhere, ask about what is on your screen, and Void answers beside the cursor and points at things. Void can look and point, never click or type.</p>
      ${c.missing.length?`<p role="alert">Install ${esc(c.missing.join(', '))} first.</p>`:''}
      ${flag('on','Turn on Void')}
      <label class="field"><span>Model</span><select class="input" data-pointer="profile"><option value="">Default route</option>${routes.map(p=>`<option value="${esc(p.id)}" ${p.id===c.profile?'selected':''}>${esc(routeLabel(p))}</option>`).join('')}</select></label>
      <p class="muted">A vision model understands pictures and icons. Any other model works from the text on the screen.</p>
      ${flag('cloud','Allow cloud and untrusted models','They get a picture of your whole screen with each question.')}
      ${chosen&&!chosen.trusted&&!c.cloud?`<p role="alert">${esc(chosen.name)} isn’t a trusted local model, so it can’t answer yet.</p>`:''}
      ${flag('listen','Listen when I press the key','Off: type the question instead.')}
      ${flag('speak','Speak the answers')}
      <label class="field"><span>Voice</span><select class="input" data-pointer="voice">${[['','Best installed'],...S.settings.voices,['system','System · eSpeak']].map(([v,n])=>`<option value="${v}" ${v===c.voice?'selected':''}>${n}</option>`).join('')}</select></label>
      <h3 class="section-title">The key</h3>
      <p>Bind a key to this command. In Hyprland's Lua config, for example:</p>
      <pre class="pointer-command"><code>${esc(`hl.bind("SUPER + grave", hl.dsp.exec_cmd("${c.command}"))`)}</code></pre>
      <p class="muted">Press it and talk. Press it again before talking to type, and once more to close. Pressing it during an answer asks something new.</p>
      <div class="manager-actions"><button type="button" class="btn" data-pointer-try ${c.on?'':'disabled'}>Try it now</button></div>
      <p class="muted">Void looks only when you ask: one picture of the screen, kept in memory and never saved. Speech and text recognition run on this PC. The last few questions are remembered for ten minutes, for follow-ups.</p>`;
  }
  async function save(change){
    S.settings.pointer=await POST('/api/pointer',{action:'settings',...change});
    if(S.dialog==='settings'&&S.settingsTab==='pointer')renderSettings();
  }
  document.addEventListener('change',e=>{
    const t=e.target,key=t.dataset?.pointer;
    if(key)save({[key]:t.type==='checkbox'?t.checked:t.value}).catch(err=>{fail(err);if(t.type==='checkbox')t.checked=!t.checked;});
  });
  document.addEventListener('click',e=>{
    if(e.target.closest('[data-pointer-try]'))POST('/api/pointer',{action:'press'}).catch(fail);
  });
  return {tab};
})();
