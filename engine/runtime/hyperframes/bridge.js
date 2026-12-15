// Runs in the generated composition, using HyperFrames' awaited frame-source contract.
const frame = document.getElementById('cvp-scene');
const playerOrigin = new URL(frame.dataset.src).origin;
function seek(time) {
  return new Promise((resolve, reject) => {
    const channel = new MessageChannel();
    const timer = setTimeout(() => { channel.port1.close(); reject(new Error('CVP player seek timed out')); }, 30000);
    channel.port1.onmessage = ({ data }) => {
      clearTimeout(timer); channel.port1.close();
      if (data.error) reject(new Error(data.error)); else resolve();
    };
    frame.contentWindow.postMessage({ type: 'cvp:seek', time }, playerOrigin, [channel.port2]);
  });
}
const ready = new Promise((resolve, reject) => {
  // Iframe load can precede completion of the player's top-level async setup.
  const onReady = (event) => {
    if (event.source !== frame.contentWindow || event.origin !== playerOrigin || event.data?.type !== 'cvp:ready') return;
    window.removeEventListener('message', onReady);
    seek(0).then(resolve, reject);
  };
  window.addEventListener('message', onReady);
});
const duration = Number(document.getElementById('root').dataset.duration);
const clock = { time: 0 };
const tl = gsap.timeline({ paused: true }).to(clock, { time: duration, duration, ease: 'none' });
window.__timelines = window.__timelines || {};
window.__timelines['cvp'] = tl;
window.__hyperframes.registerFrameSource({ element: frame, ready, render: seek });
// Register readiness before navigation; HyperFrames sets __renderReady after ready settles.
frame.src = frame.dataset.src;
