# Media and provenance · 资源来源

The release has its own artwork and sound. The city labels, weather vocabulary, six music slots and button behaviour still match the controller. Original animation characters, commercial recordings, broadcast material and personal voices are not part of this edition.

| Resource | What ships | Source / terms |
|---|---|---|
| Scenery, sprites and weather icons | Four original pixel-art travellers, eight layered landscapes, eight weather glyphs in two sizes | Procedural geometry in [scene_assets.py](../tools/scene_assets.py); no imported artwork. First-party media, subject to the project owner's release terms. |
| Display lettering | Chinese functional labels and printable ASCII, in the controller's 16-pixel glyph format | “SkyDesk Bitmap Subset,” rasterized from Noto Sans SC 2.04. The [full SIL Open Font License and Adobe notice](licenses/OFL-Noto.txt) apply to the bitmap font. The reserved font name is not the subset name. See the [upstream font](https://github.com/google/fonts/tree/main/ofl/notosanssc). No system font is needed by the build. |
| Music and alarms | Six newly composed short oscillator loops, one alarm and one focus-complete cue | [Integer synthesis](../tools/generate_assets.py), no recorded samples or third-party compositions. First-party media, subject to the project owner's release terms. |
| Speech | 156 synthesized Mandarin clips: clock, seven city names, conditions, 0–99 and forecast fragments | [Explicit cue text](source/speech-slices.json) and [offline authoring script](../tools/render_speech.py), native `cmn` voice, eSpeak NG 1.52.0 via `espeakng-loader==0.2.4`. No MBROLA, neural voice, cloned voice or original voice recording. eSpeak NG is an external GPL-3.0-or-later authoring tool, not bundled or linked into either firmware. See [upstream](https://github.com/espeak-ng/espeak-ng) and the [upstream output clarification](https://sourceforge.net/p/espeak/discussion/538920/thread/c6944a60/). First-party cue text; the output is supplied, not the engine or its language data. |

**Rebuild.** From the repository root, run `python tools/generate_assets.py`. The self-contained default input set is [labels](source/labels.json), [glyphs](source/glyphs.json), [speech waveform](source/speech.wav) and [word boundaries](source/speech-slices.json). The WAV contains only the generated cues; offsets and lengths count mono signed 16-bit samples at 6 kHz. The JSON source identifies the font SHA-256. Optional artist tools [rasterize_ui_font.py](../tools/rasterize_ui_font.py) and [render_speech.py](../tools/render_speech.py) change the frozen inputs, so they are not part of the reproducible default build. The optional font tool was run with Pillow 12.3.0.

**Verify.** Run `python tools/generate_assets.py --check` and, with a host C99 compiler, `python tools/test_media.py`. The first regenerates in a temporary directory and byte-compares the two C headers, audio bank, audio index and [manifest](resource-manifest.json). The second compares generated input against the actual firmware's C atlas decompressor and ADPCM queue/sample routine on the host. These are not on-board speaker, timing or readability tests.

| Controller contract | Verified public build |
|---|---|
| Atlas blocks 0–23 / 24–39 | Eight parallax maps split into three 3,072-byte blocks each; sixteen 1,024-byte sprite blocks. 90,112 decoded bytes, 12,468 packed. Offsets are 16-bit. |
| Audio bank and index | 164 slots; 502,268 data bytes plus 1,968 index bytes. Index record is little-endian `<IIHH>`: byte offset, byte length, sample rate, reserved zero. Music slots 1–6 are 4 kHz; all others 6 kHz. |
| ADPCM packet | One signed 16-bit starting predictor, one index and 23 low-nibble-first bytes: 47 PCM samples in 26 bytes. Final blocks repeat the last source sample as padding. |
| Host result | 40 atlas blocks and 19,318 audio blocks decoded by the release C routines. All 1,920,843 signed 12 kHz sample values entering the mixer matched the reference; 13 malformed-input checks passed in the host validators. |

Do not substitute a copied HEX file or private audio bank. Keep the index and bank from the same build. Checksums are in the [resource manifest](resource-manifest.json). The licenses of third-party components apply independently; this inventory does not choose a license for the project's own code or assets.

## Field Journal edition / 原创视觉与声音

The Ridge Crawler, Tidal Probe, Cloud Glider and City Walker are four small survey instruments rather than four versions of a common silhouette. Look for an observatory dome or antenna array on the ridge, coast lights by the water, balloons in the sky, and antenna masts over town. Their inspection lamps link the designs; wings, fins, wheels and feet use different animated shapes. The [scene preview](../docs/media/scene-preview.gif) uses the actual firmware renderer on a host with synthetic time/weather inputs; it is not a photograph or a device-timing measurement.

The six original music tracks use different envelopes, articulation and bass voicings. Their timing, slot numbers and encoded lengths are unchanged. At the decoded loop boundary the absolute last-to-first sample deltas were 8, 2, 6, 29, 28 and 13 PCM16 counts in v1.0.0, and zero in this edition. These small numbers describe the digital waveform only, not an audible listening test.

| Atlas (same 40 blocks) | Previous greedy encoder | New shortest-byte parse |
| --- | ---: | ---: |
| Previous artwork | 12,658 B | 11,161 B |
| New artwork | 14,099 B | 12,468 B |

The **same-art** saving is 1,631 B with the new design. The **shipped-atlas** saving versus the previous version is 190 B. The shortest parser runs on the authoring host; the MCU still reads exactly the old literal/backreference format and uses the same cache sizes. Neither byte count is a measured frame-rate speedup.

**Reproduce:** run `python tools/measure_media.py --compare assets/source-baseline-media.json --compare-parsers` for the current-art row, wave deltas and pose counts; `python tools/test_atlas_encoder.py` checks optimal lengths on an exhaustive short-input family and boundary cases. Baseline aggregates were generated by the same measurement routine against the archived v1.0.0 sources. To reproduce the previous-art row, copy the measurement routine and new encoder into a comparison checkout and evaluate both policies on the previous terrain()/sprite() outputs. All visual sources, music, speech provenance and font license exclusions above remain applicable.
