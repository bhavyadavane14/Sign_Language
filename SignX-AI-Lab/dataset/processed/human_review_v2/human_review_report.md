# Sign X — U and Y Human Review & Boundary Verification Report (v2)

**Status:** Machine-assisted raw-video & kinematic verification complete. **Zero labels auto-approved; zero ISL meanings inferred.**  
**Deliverables Folder:** `dataset/processed/human_review_v2/`

## 1. Per-Interval Findings (Original Raw Videos + Landmarks)

| Sample ID | Unverified Label | Source Video (FPS) | Original Window | Provisional Verdict | Proposed Window | Evidence Summary |
|:---|:---|:---|---:|:---|---:|:---|
| `V05_T022` | `U` | `video_05.mp4` (`25fps`) | `39.36–44.00s` | **`Trim Needed`** | `40.85–43.75s` | First `~1.4s` captures `'O'->'U'` transition (`cos_core` jumps `0.72->0.99`); tail releases to `'I'`. Steady plateau `40.85–43.75s` matches `V09_T006` (`cos=0.958`) & `V09_T012` (`cos=0.976`). |
| `V05_T026` | `U` | `video_05.mp4` (`25fps`) | `49.44–52.80s` | **`Rejected` (Provisional)** | `Reject` | Caption `'I [heart] U'` spans a rapid multi-letter **`Y -> O -> U`** sequence (`Y` at `49.75s`, `O` at `50.52–51.68s`, `'U'` opening only `52.00–52.84s` right at exit). Unsuitable as isolated `'U'`. |
| `V09_T006` | `U` | `video_09.mp4` (`30fps`) | `6.00–7.50s` | **`Pending` (Clean Bounds)** | `6.00–7.50s` | Holds steady two-finger `'U'` (`cos_core=0.987–1.000`) inside `5.83–7.97s` plateau before `'U For'` transition at `8.02s`. |
| `V09_T012` | `U` | `video_09.mp4` (`30fps`) | `10.50–11.50s` | **`Trim Needed`** | `10.70–11.40s` | Entry settling (`10.50–10.67s`) from `'U For UMBRELLA'` and exit drop (`11.50s+`, middle-finger tip drops `2.09->1.13`) into `'U For'`. Core `10.70–11.40s` (`22f`) matches `V05_T022` (`cos=0.976`). |
| `V05_T019` | `Y` | `video_05.mp4` (`25fps`) | `32.00–35.00s` | **`Trim Needed`** | `32.50–35.00s` | Opens from `'E'` during `32.00–32.40s`; steady `'Y'` hold runs `32.50–35.80s` (`cos_core=0.996–1.000`), matching `V11_T008` (`cos=0.926`). |
| `V11_T008` | `Y` | `video_11.mp4` (`30fps`) | `16.50–19.00s` | **`Trim Needed`** | `17.15–18.85s` | Pinky remains curled until `16.80–17.00s` (`16.54s` shows curled fist); exits ~`18.90s` into `'Y FOR'`. Core `17.15–18.85s` (`52f`) holds cleanly (`cos_core>=0.991`). |

## 2. Re-Check of Preliminary Hypotheses
- **`V05_T022` contains `'U'` within longer fingerspelling:** **Confirmed** — sits inside `'I LOVE Y-O-U'`, requires trimming `'O'->'U'` transition (`40.85–43.75s`).
- **`V05_T026` contains changing gestures:** **Confirmed & escalated** — contains full `'Y -> O -> U'` spelling across `3.36s`; `'U'` is not isolated and should be rejected.
- **`V09_T006` appears comparatively consistent:** **Confirmed** — clean hold `6.00–7.50s`.
- **`V09_T012` close to `'U For UMBRELLA'` transition:** **Confirmed** — touches both pre- and post-`'U For UMBRELLA'` transitions; trim to `10.70–11.40s`.

## 3. Can `U` or `Y` Be Used for Training Yet?
**No — not until human sign-off.** Zero intervals have confirmed ISL meanings or approved final labels. Furthermore, once `V05_T026` is rejected, `U` has only `2` videos (`V05` x1 clip, `V09` x2 clips) and `Y` has only `2` videos (`V05` x1 clip, `V11` x1 clip), which only allows a binary classifier (`U` vs `Y`) across `3` videos — NOT a 3-way `(train, val, test)` split per class without overlapping videos!
