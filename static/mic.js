// Send 50 ms mono PCM frames to the voice activity detector.
class AutomataMic extends AudioWorkletProcessor {
  constructor(){
    super();
    this.frame=new Int16Array(800);
    this.pos=0;
  }
  process(inputs){
    const channel=inputs[0]?.[0];
    if(channel)for(const sample of channel){
      this.frame[this.pos++]=Math.min(32767,Math.max(-32768,sample*32768));
      if(this.pos===this.frame.length){
        this.port.postMessage(this.frame,[this.frame.buffer]);
        this.frame=new Int16Array(800);
        this.pos=0;
      }
    }
    return true;
  }
}
registerProcessor('automata-mic',AutomataMic);
