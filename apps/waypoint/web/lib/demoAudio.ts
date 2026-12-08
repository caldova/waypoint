type Clip = {
  audioContext: AudioContext;
  ready: Promise<AudioBuffer>;
  request: number;
  source?: AudioBufferSourceNode;
};

let context: AudioContext | undefined;
let unlocking: Promise<void> | undefined;
const clips = new Map<string, Clip>();

function unlock() {
  if (!context || unlocking) return;
  unlocking = context.resume();
  void unlocking.then(
    () => {
      unlocking = undefined;
      if (context?.state === "running") {
        window.removeEventListener("pointerdown", unlock, true);
        window.removeEventListener("keydown", unlock, true);
      }
    },
    (error) => {
      unlocking = undefined;
      console.warn("Unable to unlock demo audio.", error);
    },
  );
}

function load(src: string): Clip {
  const cached = clips.get(src);
  if (cached) return cached;
  if (!context) {
    context = new AudioContext();
    window.addEventListener("pointerdown", unlock, true);
    window.addEventListener("keydown", unlock, true);
  }
  const audioContext = context;
  const ready = fetch(src)
    .then((response) => {
      if (!response.ok) throw new Error(`Audio request failed (${response.status}): ${src}`);
      return response.arrayBuffer();
    })
    .then((bytes) => audioContext.decodeAudioData(bytes));
  const clip = { audioContext, ready, request: 0 };
  clips.set(src, clip);
  void ready.catch((error) => console.warn(`Unable to prepare demo audio: ${src}`, error));
  return clip;
}

/** Fetch and decode once, without starting an audio source or bypassing autoplay policy. */
export function preloadSound(src: string) {
  try {
    load(src);
  } catch (error) {
    console.warn(`Unable to prepare demo audio: ${src}`, error);
  }
}

export function playSound(src: string) {
  void (async () => {
    const clip = load(src);
    const { audioContext } = clip;
    const request = ++clip.request;
    if (audioContext.state !== "running") {
      if (!unlocking) {
        console.warn("Demo audio requires a user interaction before playback.");
        return;
      }
      await unlocking;
    }
    const buffer = await clip.ready;
    if (request !== clip.request) return;
    if (audioContext.state !== "running") {
      console.warn("Demo audio is suspended; interact with the page to enable playback.");
      return;
    }
    clip.source?.stop();
    const source = audioContext.createBufferSource();
    source.buffer = buffer;
    source.connect(audioContext.destination);
    clip.source = source;
    source.addEventListener("ended", () => {
      source.disconnect();
      if (clip.source === source) clip.source = undefined;
    }, { once: true });
    source.start();
  })().catch((error) => console.warn(`Unable to play demo audio: ${src}`, error));
}

/** Also cancels a playback request still waiting for decoding or the first gesture. */
export function stopSound(src: string) {
  const clip = clips.get(src);
  if (!clip) return;
  clip.request++;
  clip.source?.stop();
}
