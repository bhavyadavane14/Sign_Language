# Sign X — Step 3 Preprocessing & Splitting Report

## 1. Sequence Dataset Dimensions
- **Base unaugmented sequences:** `218` across `17` videos
- **Sequence shape:** `[30, 140]` (`T=30` frames, `F=140` spatial-preserving features)
- **Total classes (normalized candidate labels):** `163`

## 2. Leakage-Free Video-Grouped Splits

| Split | Source Videos | Base Sequences | Base % | Exported Sequences (w/ Aug) | Unique Classes |
| :--- | :--- | ---: | ---: | ---: | ---: |
| Train | `V01, V02, V04, V05, V06, V08, V09, V12, V14, V16, V17` | 145 | 66.51% | 435 | 118 |
| Val | `V03, V10, V11` | 37 | 16.97% | 37 | 33 |
| Test | `V07, V13, V15` | 36 | 16.51% | 36 | 25 |

## 3. Class Sufficiency & Generalization Limitations
- **Classes appearing in >= 2 source videos (`14`):** `['0', '2', '5', 'a', 'a-r', 'arpita', 'for', 'how', 'is', 't', 'today', 'u', 'y', 'you']`
- **Classes with insufficient independent examples (`1` source video only):** `149/163`
- **Val classes unseen in Train (`25`):** `['a for apple', 'a-', 'apple', 'b', 'b for ball', 'ball', 'beautiful', 'bonus wordi', 'c', 'cat', 'd', 'dog', 'good job', 'how to', 'i-', 'iam sorry', 'iwill', 'iwill teach you', 'now let s learn something', 'study time', 'x', 'x for x-ray', 'y for', 'you are beautiful', 'z for zero']`
- **Test classes unseen in Train (`20`):** `['1', '10', '2e', '2e 12', '3', '4', '6', '7', '8', '9', 'can', 'd1', 'go', 'numbers 0 to 10', 'on', 'tawia numbers to 10', 'thanks for watchin', 'tomorrow', 'we', 'yesterday']`

### Engineering Notes
- Augmentation (`2` copies/train sequence: mild temporal warp + `sigma=0.005` coordinate jitter + `0.95–1.05` scale) was applied **strictly after** the `video_id` split and **only** to `X_train`.
- No horizontal flipping was applied (preserves ISL left/right hand identity).
- Missing hands remain `0.0` explicitly gated by `left_present`, `right_present`, `both_present`, and `frame_valid_mask`.
