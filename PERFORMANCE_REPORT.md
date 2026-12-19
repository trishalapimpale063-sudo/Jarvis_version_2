# Desktop performance

Measurements were made on the Windows Dell laptop with an Intel Core Ultra 5 225H, 14 logical processors and approximately 15.52 GiB of usable physical memory. No GPU or NPU acceleration was required. Runs used separate processes with synthetic settings and no paid providers.

## Current desktop and voice orb

[Raw samples](engineering-evidence/performance-orb.json) contain three runs per workload per edition. The harness alternates edition order. The window timer starts before importing Qt and ends after showing the window and processing events once. Specialist time is the coordinator's elapsed time. Each p95 is the largest of three observations by nearest rank. This sample is too small for a reliable tail estimate.

| Workload | Median ms | p95 ms | Highest observed tree MiB | Median tree CPU as % of one logical core | Result |
|---|---:|---:|---:|---:|---|
| Baseline window | 576 | 3,680 | 88.54 | 48.9 | 3 opens |
| Voice orb window | 593 | 614 | 89.54 | 52.5 | 3 opens |
| Baseline ATHENA | 1,041 | 1,098 | 104.07 | 82.7 | 3 complete |
| Current ATHENA | 1,009 | 1,258 | 103.55 | 76.4 | 3 complete |
| Baseline ATHENA + NEXUS request | 1,026 | 1,103 | 104.08 | 84.9 | 3 partial, NEXUS rejected |
| Current ATHENA + NEXUS | 2,092 | 2,109 | 104.76 | 87.5 | 3 complete |

Each physics request used moment of inertia 2 kg·m² and angular velocity −3 rad/s. Every rendered answer contained −6 with the expected mass prefix. The automatic check only recognizes this numeric pattern. It cannot validate the derivation or attest that both workers ran. The baseline host refused the current NEXUS source because its digest differed from the reviewed version. Only ATHENA contributed to the three partial responses. The current host activated both workers, used two tools and reported zero model calls, tokens and dollars per review. The review added about 1.08 seconds over ATHENA alone. This one task gives no evidence that a second agent generally improves answers.

The sampler polls approximately every 75 ms. Summed resident memory can double-count shared pages or miss short peaks. The CPU estimate includes interpreter startup and misses work after the last sample. Over the first second after opening, median UI process CPU was 10.7% of a core before and 20.0% with the animated preset. This includes the entrance animation. It is too short for a steady-state idle estimate. The upper observed memory value of 104.76 MiB covers the measured synthetic workflow only. Live audio, indexing, large files, local model weights, browser sessions and prolonged use require separate measurement.

## Original paired engineering run

The [earlier measurements](engineering-evidence/performance.json) used compatible packages for both revisions and the earlier desktop appearance. Each specialist workload completed three times per edition. These results support comparison across the original repair. There are no tree CPU or memory samples for this batch.

| Workload | Baseline median / p95 ms | Repaired median / p95 ms |
|---|---:|---:|
| Window | 472 / 10,631 | 491 / 499 |
| ATHENA | 1,004 / 1,192 | 929 / 1,118 |
| ATHENA and NEXUS | 1,951 / 2,113 | 1,947 / 2,026 |

The unusually slow first baseline import was retained. File cache and competing work were uncontrolled. Do not infer a ten-second startup improvement from one outlier.

## Windows shell

Windows opened a redirected copy of the installed shortcut in [2.89 seconds during the earlier run](engineering-evidence/shortcut.json) and [7.13 seconds with the updated desktop](engineering-evidence/shortcut-orb.json). The second check ran concurrently with the desktop suite. Both used a disposable empty configuration and a separate instance lock. This measures time to a visible window, including shell and process startup. Neither observation measures time to a connected microphone or model.
