function $({source:e,startSeconds:t,duration:r,title:n,onController:l,onTime:i,onError:o}){
  var CHANNEL="deeptutor-bilibili-embed",ORIGIN="http://127.0.0.1:8768";
  var h=(0,b.useRef)(null),{t:d}=(0,v.Bd)();
  var cb=(0,b.useRef)({onController:l,onTime:i,onError:o,translate:d});
  cb.current={onController:l,onTime:i,onError:o,translate:d};
  var live=(0,b.useState)({text:"",visible:!0,ready:!1});
  var setLive=live[1];
  live=live[0];
  function showLive(text,visible,ready){
    setLive(function(prev){
      if(prev.text===text&&prev.visible===visible&&prev.ready===ready)return prev;
      return {text:text,visible:visible,ready:ready};
    });
  }
  var state=(0,b.useRef)(null);
  if(state.current===null){var start=Math.max(0,Number(t)||0);state.current={time:start,duration:Math.max(0,Number(r)||0),wanted:start,pending:true,rate:1,ready:false};}
  var send=(0,b.useRef)(null);
  var controller=(0,b.useMemo)(()=>{
    function post(name,extra){
      var frame=h.current;
      if(!frame||!frame.contentWindow)return;
      try{
        var data={channel:CHANNEL,type:"command",name:name};
        if(extra)Object.keys(extra).forEach(function(key){data[key]=extra[key]});
        frame.contentWindow.postMessage(data,ORIGIN);
      }catch(_){/* the iframe may still be navigating */}
    }
    send.current=post;
    return{
      currentTime:()=>state.current.time,
      duration:()=>state.current.duration||Number(r)||0,
      playbackRate:()=>state.current.rate,
      seek:value=>{
        var now=Number(value);if(!Number.isFinite(now))return;
        var s=state.current,high=Math.max(0,(s.duration||Number(r)||0)-.02),target=Math.min(high,Math.max(0,now));
        s.time=target;s.wanted=target;s.pending=true;post("seek",{time:target});
        cb.current.onTime(target,s.duration||Number(r)||0);
      },
      setPlaybackRate:value=>{
        var rate=Math.min(2.5,Math.max(.5,Number(value)||1));
        state.current.rate=rate;post("setRate",{rate:rate});
      },
      play:()=>post("play"),
      pause:()=>post("pause"),
      destroy:()=>{},
      tracksPosition:!0
    };
  },[]);
  (0,b.useEffect)(function(){cb.current.onController(controller);return function(){cb.current.onController(null)}},[controller]);
  (0,b.useEffect)(function(){
    var frame=h.current;
    function onMessage(event){
      if(!frame||event.source!==frame.contentWindow||event.origin!==ORIGIN)return;
      var m=event.data;
      if(!m||m.channel!==CHANNEL)return;
      var s=state.current;
      if(m.type==="error"){
        s.ready=false;
        showLive("",false,true);
        cb.current.onError(String(m.message||"内嵌播放器加载失败，请稍后重试。"));
        return;
      }
      if(m.type!=="state"||!Number.isFinite(Number(m.currentTime)))return;
      var now=Math.max(0,Number(m.currentTime)),dur=Number(m.duration);
      s.time=now;
      if(Number.isFinite(dur)&&dur>0)s.duration=dur;
      var rate=Number(m.playbackRate);if(Number.isFinite(rate)&&rate>0)s.rate=rate;
      if(!m.ready)return;
      s.ready=true;
      if(s.pending){
        if(Math.abs(s.wanted-now)>.45){
          /* Commands sent while the child was loading can be dropped. Retry
             only an explicit (or initial) seek until the child reaches it. */
          if(send.current)send.current("seek",{time:s.wanted});
          return;
        }
        s.pending=false;
      }
      /* Normal playback advances between state messages. Never treat that
         advance as failure to reach the old position and seek it backwards. */
      s.wanted=now;
      /* The player's subtitle switch controls its in-video overlay only.
         DeepTutor's live caption below the video always follows the caption
         reported in state, whether that overlay is on or off. */
      showLive(String(m.caption||""),true,true);
      cb.current.onTime(now,s.duration||Number(r)||0);
    }
    window.addEventListener("message",onMessage);
    return function(){window.removeEventListener("message",onMessage)};
  },[]);
  var query=new URLSearchParams({bvid:e.bvid,p:String(e.page),t:String(Math.max(0,Math.floor(Number(t)||0))),embedded:"1"});
  var frame=(0,a.jsx)("iframe",{ref:h,src:"http://127.0.0.1:8768/embed?"+query.toString(),title:n,className:"aspect-video h-full w-full border-0 bg-black",allow:"autoplay; fullscreen; picture-in-picture",allowFullScreen:!0,loading:"eager",referrerPolicy:"strict-origin-when-cross-origin"});
  var caption=live.visible?(0,a.jsx)("div",{"data-testid":"bilibili-live-caption",className:"rounded-xl bg-[var(--card)] px-4 py-3 shadow-[var(--dt-shadow-xs,0_0_0_1px_rgba(0,0,0,0.06))]",children:[
    (0,a.jsx)("div",{className:"text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--primary)]",children:"实时字幕"}),
    (0,a.jsx)("p",{"aria-live":"polite",className:"mt-1 whitespace-pre-wrap break-words text-[15px] font-medium leading-7 text-[var(--foreground)]",children:live.text||(live.ready?"…":"正在加载字幕…")})
  ]}):null;
  return(0,a.jsx)("div",{className:"flex w-full flex-col gap-3",children:[
    (0,a.jsx)("div",{className:"relative aspect-video w-full overflow-hidden rounded-2xl bg-black shadow-[0_18px_50px_rgba(0,0,0,0.18)]",children:frame}),
    caption
  ]});
}
