# Sounds

- `audience-cheers.mp3`: "Audience Cheers Variation 3" from ProductionCrate (SoundsCrate), used under Seth Juarez's ProductionCrate license.
  Copied from the Alaska demo. Played when the fine-tuned (cheapest) monthly cost on the Quality page is clicked (`?sound=0` mutes it).
- `kazoo-step.mp3`: "Kazoo Short Fall 4" from ProductionCrate (SoundsCrate), used under Seth Juarez's ProductionCrate license.
  Trimmed to 0.5 s with a 0.08 s fade-out, lowered 6 dB, and encoded as 128 kbps mono MP3. Played on each forward step of the
  Quality page (`?sound=0` mutes it).

Clips are fetched and decoded once when the page loads with sound enabled. The first pointer or keyboard interaction
unlocks a shared Web Audio context without playing a warmup sound. Muting or leaving the page stops pending playback.