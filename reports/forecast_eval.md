# Forecast evaluation

Learned statistical forecast from reanalysis state, not a weather model. Claims concern calibration and decisions.
The 2010-2020 normals are slightly in-sample; heat-wave labels are rare, so Brier and F1 are noisy.
Fit: 2010-2021; validation: 2022-2023; calibration: 2024 (unused); test: 2025; replay: 2026.
Fit rows per lead capped at 1000000 with seed 42 and date-wise cell sampling.

| Season | Model | Lead | Group | Value | RMSE | MAE | Brier | F1 |
|---|---|---:|---|---:|---:|---:|---:|---:|
| test | persistence | 1 | all | 0 | 1.7806 | 1.3342 | 0.0300 | 0.7408 |
| test | persistence | 1 | month | 3 | 2.0372 | 1.5458 | 0.0000 | 0.0000 |
| test | persistence | 1 | month | 4 | 1.3082 | 1.0013 | 0.0585 | 0.8029 |
| test | persistence | 1 | month | 5 | 1.6709 | 1.2688 | 0.0341 | 0.6961 |
| test | persistence | 1 | month | 6 | 1.9899 | 1.4952 | 0.0281 | 0.5094 |
| test | persistence | 1 | month | 7 | 2.3712 | 2.1724 | 0.0000 | 0.0000 |
| test | persistence | 1 | quadrant | 0 | 1.8308 | 1.4321 | 0.0526 | 0.7644 |
| test | persistence | 1 | quadrant | 1 | 1.9104 | 1.4266 | 0.0341 | 0.7380 |
| test | persistence | 1 | quadrant | 2 | 1.6932 | 1.2480 | 0.0227 | 0.7172 |
| test | persistence | 1 | quadrant | 3 | 1.6774 | 1.2301 | 0.0103 | 0.6344 |
| test | persistence | 2 | all | 0 | 2.6447 | 2.0419 | 0.0716 | 0.3936 |
| test | persistence | 2 | month | 3 | 3.1133 | 2.5244 | 0.0000 | 0.0000 |
| test | persistence | 2 | month | 4 | 2.0559 | 1.6533 | 0.1651 | 0.4360 |
| test | persistence | 2 | month | 5 | 2.4726 | 1.8645 | 0.0792 | 0.3840 |
| test | persistence | 2 | month | 6 | 2.8348 | 2.1267 | 0.0444 | 0.1903 |
| test | persistence | 2 | month | 7 | 2.7225 | 2.3503 | 0.0000 | 0.0000 |
| test | persistence | 2 | quadrant | 0 | 2.7461 | 2.1241 | 0.1278 | 0.4436 |
| test | persistence | 2 | quadrant | 1 | 2.8718 | 2.2166 | 0.0841 | 0.3691 |
| test | persistence | 2 | quadrant | 2 | 2.5061 | 1.9377 | 0.0546 | 0.3303 |
| test | persistence | 2 | quadrant | 3 | 2.4309 | 1.8892 | 0.0201 | 0.2856 |
| test | persistence | 3 | all | 0 | 3.2062 | 2.5114 | 0.0994 | 0.1784 |
| test | persistence | 3 | month | 3 | 3.6082 | 2.9201 | 0.0000 | 0.0000 |
| test | persistence | 3 | month | 4 | 2.6740 | 2.2073 | 0.2481 | 0.1538 |
| test | persistence | 3 | month | 5 | 3.0786 | 2.3073 | 0.1022 | 0.2781 |
| test | persistence | 3 | month | 6 | 3.4033 | 2.6074 | 0.0504 | 0.0381 |
| test | persistence | 3 | month | 7 | 3.3580 | 2.8886 | 0.0000 | 0.0000 |
| test | persistence | 3 | quadrant | 0 | 3.2658 | 2.5508 | 0.1816 | 0.2336 |
| test | persistence | 3 | quadrant | 1 | 3.4661 | 2.6947 | 0.1122 | 0.1756 |
| test | persistence | 3 | quadrant | 2 | 3.0329 | 2.4027 | 0.0779 | 0.0595 |
| test | persistence | 3 | quadrant | 3 | 3.0399 | 2.3975 | 0.0258 | 0.0769 |
| test | climatology | 1 | all | 0 | 3.1871 | 2.5834 | 0.0413 | 0.0000 |
| test | climatology | 1 | month | 3 | 3.1667 | 2.5932 | 0.0000 | 0.0000 |
| test | climatology | 1 | month | 4 | 3.3337 | 2.8461 | 0.1134 | 0.0000 |
| test | climatology | 1 | month | 5 | 2.9181 | 2.1806 | 0.0376 | 0.0000 |
| test | climatology | 1 | month | 6 | 3.3402 | 2.7455 | 0.0157 | 0.0000 |
| test | climatology | 1 | month | 7 | 2.5176 | 2.0284 | 0.0000 | 0.0000 |
| test | climatology | 1 | quadrant | 0 | 3.1432 | 2.6144 | 0.0813 | 0.0000 |
| test | climatology | 1 | quadrant | 1 | 3.2059 | 2.6724 | 0.0467 | 0.0000 |
| test | climatology | 1 | quadrant | 2 | 3.0521 | 2.4019 | 0.0280 | 0.0000 |
| test | climatology | 1 | quadrant | 3 | 3.3405 | 2.6448 | 0.0092 | 0.0000 |
| test | climatology | 2 | all | 0 | 3.1952 | 2.5943 | 0.0413 | 0.0000 |
| test | climatology | 2 | month | 3 | 3.2171 | 2.6589 | 0.0000 | 0.0000 |
| test | climatology | 2 | month | 4 | 3.3337 | 2.8461 | 0.1134 | 0.0000 |
| test | climatology | 2 | month | 5 | 2.9181 | 2.1806 | 0.0376 | 0.0000 |
| test | climatology | 2 | month | 6 | 3.3402 | 2.7455 | 0.0157 | 0.0000 |
| test | climatology | 2 | month | 7 | 2.5834 | 2.0260 | 0.0000 | 0.0000 |
| test | climatology | 2 | quadrant | 0 | 3.1425 | 2.6118 | 0.0813 | 0.0000 |
| test | climatology | 2 | quadrant | 1 | 3.2073 | 2.6758 | 0.0467 | 0.0000 |
| test | climatology | 2 | quadrant | 2 | 3.0661 | 2.4186 | 0.0280 | 0.0000 |
| test | climatology | 2 | quadrant | 3 | 3.3579 | 2.6710 | 0.0092 | 0.0000 |
| test | climatology | 3 | all | 0 | 3.2075 | 2.5990 | 0.0413 | 0.0000 |
| test | climatology | 3 | month | 3 | 3.2421 | 2.6716 | 0.0000 | 0.0000 |
| test | climatology | 3 | month | 4 | 3.3337 | 2.8461 | 0.1134 | 0.0000 |
| test | climatology | 3 | month | 5 | 2.9181 | 2.1806 | 0.0376 | 0.0000 |
| test | climatology | 3 | month | 6 | 3.3402 | 2.7455 | 0.0157 | 0.0000 |
| test | climatology | 3 | month | 7 | 3.0957 | 2.3094 | 0.0000 | 0.0000 |
| test | climatology | 3 | quadrant | 0 | 3.1397 | 2.6047 | 0.0813 | 0.0000 |
| test | climatology | 3 | quadrant | 1 | 3.1987 | 2.6606 | 0.0467 | 0.0000 |
| test | climatology | 3 | quadrant | 2 | 3.1037 | 2.4418 | 0.0280 | 0.0000 |
| test | climatology | 3 | quadrant | 3 | 3.3808 | 2.6890 | 0.0092 | 0.0000 |
| test | damped persistence | 1 | all | 0 | 1.7157 | 1.3057 | 0.0320 | 0.5587 |
| test | damped persistence | 1 | month | 3 | 1.9289 | 1.4816 | 0.0000 | 0.0000 |
| test | damped persistence | 1 | month | 4 | 1.3641 | 1.1136 | 0.0856 | 0.5520 |
| test | damped persistence | 1 | month | 5 | 1.5851 | 1.1781 | 0.0281 | 0.6175 |
| test | damped persistence | 1 | month | 6 | 1.9227 | 1.4480 | 0.0157 | 0.4462 |
| test | damped persistence | 1 | month | 7 | 1.7006 | 1.4818 | 0.0000 | 0.0000 |
| test | damped persistence | 1 | quadrant | 0 | 1.7531 | 1.4016 | 0.0631 | 0.5905 |
| test | damped persistence | 1 | quadrant | 1 | 1.8246 | 1.3866 | 0.0301 | 0.6574 |
| test | damped persistence | 1 | quadrant | 2 | 1.6355 | 1.2196 | 0.0267 | 0.3037 |
| test | damped persistence | 1 | quadrant | 3 | 1.6423 | 1.2151 | 0.0083 | 0.1949 |
| test | damped persistence | 2 | all | 0 | 2.4218 | 1.9013 | 0.0420 | 0.0927 |
| test | damped persistence | 2 | month | 3 | 2.7358 | 2.2612 | 0.0000 | 0.0000 |
| test | damped persistence | 2 | month | 4 | 2.1285 | 1.7714 | 0.1193 | 0.0062 |
| test | damped persistence | 2 | month | 5 | 2.2079 | 1.6261 | 0.0344 | 0.3194 |
| test | damped persistence | 2 | month | 6 | 2.6290 | 2.0159 | 0.0158 | 0.0000 |
| test | damped persistence | 2 | month | 7 | 1.4307 | 1.1774 | 0.0000 | 0.0000 |
| test | damped persistence | 2 | quadrant | 0 | 2.4716 | 1.9944 | 0.0813 | 0.1458 |
| test | damped persistence | 2 | quadrant | 1 | 2.5687 | 2.0283 | 0.0488 | 0.0510 |
| test | damped persistence | 2 | quadrant | 2 | 2.3082 | 1.7962 | 0.0289 | 0.0222 |
| test | damped persistence | 2 | quadrant | 3 | 2.3291 | 1.7862 | 0.0089 | 0.0000 |
| test | damped persistence | 3 | all | 0 | 2.7929 | 2.2196 | 0.0435 | 0.0084 |
| test | damped persistence | 3 | month | 3 | 3.0257 | 2.4897 | 0.0000 | 0.0000 |
| test | damped persistence | 3 | month | 4 | 2.6030 | 2.1866 | 0.1192 | 0.0000 |
| test | damped persistence | 3 | month | 5 | 2.5699 | 1.8820 | 0.0405 | 0.0345 |
| test | damped persistence | 3 | month | 6 | 3.0260 | 2.4062 | 0.0158 | 0.0000 |
| test | damped persistence | 3 | month | 7 | 2.0489 | 1.6530 | 0.0000 | 0.0000 |
| test | damped persistence | 3 | quadrant | 0 | 2.7897 | 2.2666 | 0.0872 | 0.0154 |
| test | damped persistence | 3 | quadrant | 1 | 2.9124 | 2.3366 | 0.0488 | 0.0000 |
| test | damped persistence | 3 | quadrant | 2 | 2.6795 | 2.1119 | 0.0289 | 0.0036 |
| test | damped persistence | 3 | quadrant | 3 | 2.7851 | 2.1633 | 0.0089 | 0.0000 |
| test | LightGBM | 1 | all | 0 | 1.6880 | 1.2647 | 0.0306 | 0.5954 |
| test | LightGBM | 1 | month | 3 | 1.8947 | 1.4010 | 0.0000 | 0.0000 |
| test | LightGBM | 1 | month | 4 | 1.3026 | 1.0364 | 0.0830 | 0.6047 |
| test | LightGBM | 1 | month | 5 | 1.6052 | 1.1869 | 0.0274 | 0.5876 |
| test | LightGBM | 1 | month | 6 | 1.8897 | 1.4384 | 0.0130 | 0.5455 |
| test | LightGBM | 1 | month | 7 | 1.4210 | 1.2266 | 0.0000 | 0.0000 |
| test | LightGBM | 1 | quadrant | 0 | 1.7087 | 1.3534 | 0.0564 | 0.6468 |
| test | LightGBM | 1 | quadrant | 1 | 1.7936 | 1.3452 | 0.0314 | 0.6426 |
| test | LightGBM | 1 | quadrant | 2 | 1.5926 | 1.1636 | 0.0265 | 0.3837 |
| test | LightGBM | 1 | quadrant | 3 | 1.6505 | 1.1966 | 0.0080 | 0.3188 |
| test | LightGBM | 2 | all | 0 | 2.4272 | 1.8767 | 0.0428 | 0.1045 |
| test | LightGBM | 2 | month | 3 | 2.7317 | 2.1600 | 0.0000 | 0.0000 |
| test | LightGBM | 2 | month | 4 | 2.0805 | 1.6721 | 0.1207 | 0.1005 |
| test | LightGBM | 2 | month | 5 | 2.3037 | 1.7054 | 0.0362 | 0.1544 |
| test | LightGBM | 2 | month | 6 | 2.6131 | 2.0386 | 0.0159 | 0.0000 |
| test | LightGBM | 2 | month | 7 | 1.2432 | 1.0660 | 0.0000 | 0.0000 |
| test | LightGBM | 2 | quadrant | 0 | 2.4404 | 1.9138 | 0.0797 | 0.1875 |
| test | LightGBM | 2 | quadrant | 1 | 2.5785 | 1.9979 | 0.0536 | 0.0029 |
| test | LightGBM | 2 | quadrant | 2 | 2.2913 | 1.7608 | 0.0290 | 0.0475 |
| test | LightGBM | 2 | quadrant | 3 | 2.3896 | 1.8343 | 0.0089 | 0.0000 |
| test | LightGBM | 3 | all | 0 | 2.8017 | 2.2138 | 0.0432 | 0.0015 |
| test | LightGBM | 3 | month | 3 | 3.0905 | 2.5266 | 0.0000 | 0.0000 |
| test | LightGBM | 3 | month | 4 | 2.4448 | 1.9779 | 0.1192 | 0.0000 |
| test | LightGBM | 3 | month | 5 | 2.6824 | 1.9992 | 0.0393 | 0.0065 |
| test | LightGBM | 3 | month | 6 | 3.0191 | 2.4320 | 0.0158 | 0.0000 |
| test | LightGBM | 3 | month | 7 | 2.1908 | 1.6863 | 0.0000 | 0.0000 |
| test | LightGBM | 3 | quadrant | 0 | 2.7282 | 2.1903 | 0.0860 | 0.0030 |
| test | LightGBM | 3 | quadrant | 1 | 2.9076 | 2.3123 | 0.0488 | 0.0000 |
| test | LightGBM | 3 | quadrant | 2 | 2.6890 | 2.1115 | 0.0289 | 0.0000 |
| test | LightGBM | 3 | quadrant | 3 | 2.8759 | 2.2409 | 0.0089 | 0.0000 |
| replay | persistence | 1 | all | 0 | 1.7479 | 1.3655 | 0.0740 | 0.6552 |
| replay | persistence | 1 | month | 5 | 1.7479 | 1.3655 | 0.0740 | 0.6552 |
| replay | persistence | 1 | quadrant | 0 | 2.1153 | 1.7195 | 0.1517 | 0.7266 |
| replay | persistence | 1 | quadrant | 1 | 1.9772 | 1.6446 | 0.1130 | 0.5204 |
| replay | persistence | 1 | quadrant | 2 | 1.6111 | 1.2468 | 0.0312 | 0.5390 |
| replay | persistence | 1 | quadrant | 3 | 1.1139 | 0.8510 | 0.0000 | 0.0000 |
| replay | persistence | 2 | all | 0 | 2.5351 | 1.9953 | 0.1526 | 0.3062 |
| replay | persistence | 2 | month | 5 | 2.5351 | 1.9953 | 0.1526 | 0.3062 |
| replay | persistence | 2 | quadrant | 0 | 3.0182 | 2.5439 | 0.3622 | 0.3718 |
| replay | persistence | 2 | quadrant | 1 | 3.0937 | 2.4815 | 0.1957 | 0.1775 |
| replay | persistence | 2 | quadrant | 2 | 2.0199 | 1.5384 | 0.0525 | 0.1961 |
| replay | persistence | 2 | quadrant | 3 | 1.7166 | 1.4173 | 0.0000 | 0.0000 |
| replay | persistence | 3 | all | 0 | 2.8163 | 2.1208 | 0.1793 | 0.1930 |
| replay | persistence | 3 | month | 5 | 2.7439 | 2.0229 | 0.1729 | 0.2160 |
| replay | persistence | 3 | month | 6 | 3.3993 | 3.0019 | 0.2364 | 0.0000 |
| replay | persistence | 3 | quadrant | 0 | 3.2538 | 2.6124 | 0.4598 | 0.2177 |
| replay | persistence | 3 | quadrant | 1 | 3.5054 | 2.5427 | 0.2029 | 0.1467 |
| replay | persistence | 3 | quadrant | 2 | 2.2920 | 1.8466 | 0.0544 | 0.1371 |
| replay | persistence | 3 | quadrant | 3 | 1.8969 | 1.4815 | 0.0000 | 0.0000 |
| replay | climatology | 1 | all | 0 | 1.7009 | 1.3255 | 0.0667 | 0.0000 |
| replay | climatology | 1 | month | 5 | 1.7009 | 1.3255 | 0.0667 | 0.0000 |
| replay | climatology | 1 | quadrant | 0 | 2.1553 | 1.8477 | 0.1887 | 0.0000 |
| replay | climatology | 1 | quadrant | 1 | 2.0859 | 1.6828 | 0.0582 | 0.0000 |
| replay | climatology | 1 | quadrant | 2 | 1.3119 | 1.0209 | 0.0188 | 0.0000 |
| replay | climatology | 1 | quadrant | 3 | 0.9247 | 0.7504 | 0.0013 | 0.0000 |
| replay | climatology | 2 | all | 0 | 1.9481 | 1.5277 | 0.0667 | 0.0000 |
| replay | climatology | 2 | month | 5 | 1.9481 | 1.5277 | 0.0667 | 0.0000 |
| replay | climatology | 2 | quadrant | 0 | 2.2115 | 1.9106 | 0.1887 | 0.0000 |
| replay | climatology | 2 | quadrant | 1 | 2.5413 | 2.0623 | 0.0582 | 0.0000 |
| replay | climatology | 2 | quadrant | 2 | 1.4139 | 1.1189 | 0.0188 | 0.0000 |
| replay | climatology | 2 | quadrant | 3 | 1.3540 | 1.0189 | 0.0013 | 0.0000 |
| replay | climatology | 3 | all | 0 | 2.0325 | 1.6531 | 0.0667 | 0.0000 |
| replay | climatology | 3 | month | 5 | 2.0414 | 1.6338 | 0.0740 | 0.0000 |
| replay | climatology | 3 | month | 6 | 1.9508 | 1.8270 | 0.0008 | 0.0000 |
| replay | climatology | 3 | quadrant | 0 | 2.2473 | 1.9754 | 0.1886 | 0.0000 |
| replay | climatology | 3 | quadrant | 1 | 2.6451 | 2.2234 | 0.0581 | 0.0000 |
| replay | climatology | 3 | quadrant | 2 | 1.5270 | 1.2548 | 0.0188 | 0.0000 |
| replay | climatology | 3 | quadrant | 3 | 1.4646 | 1.1589 | 0.0012 | 0.0000 |
| replay | damped persistence | 1 | all | 0 | 1.6180 | 1.2546 | 0.0596 | 0.6528 |
| replay | damped persistence | 1 | month | 5 | 1.6180 | 1.2546 | 0.0596 | 0.6528 |
| replay | damped persistence | 1 | quadrant | 0 | 1.9347 | 1.5749 | 0.1363 | 0.7072 |
| replay | damped persistence | 1 | quadrant | 1 | 1.8708 | 1.5191 | 0.0731 | 0.5668 |
| replay | damped persistence | 1 | quadrant | 2 | 1.4762 | 1.1438 | 0.0288 | 0.4444 |
| replay | damped persistence | 1 | quadrant | 3 | 1.0247 | 0.7804 | 0.0000 | 0.0000 |
| replay | damped persistence | 2 | all | 0 | 2.1724 | 1.7058 | 0.0970 | 0.2035 |
| replay | damped persistence | 2 | month | 5 | 2.1724 | 1.7058 | 0.0970 | 0.2035 |
| replay | damped persistence | 2 | quadrant | 0 | 2.4891 | 2.1113 | 0.2598 | 0.2671 |
| replay | damped persistence | 2 | quadrant | 1 | 2.7438 | 2.1616 | 0.0930 | 0.0301 |
| replay | damped persistence | 2 | quadrant | 2 | 1.6861 | 1.3248 | 0.0354 | 0.0433 |
| replay | damped persistence | 2 | quadrant | 3 | 1.5199 | 1.2254 | 0.0000 | 0.0000 |
| replay | damped persistence | 3 | all | 0 | 2.2670 | 1.7985 | 0.0867 | 0.0424 |
| replay | damped persistence | 3 | month | 5 | 2.2386 | 1.7390 | 0.0937 | 0.0436 |
| replay | damped persistence | 3 | month | 6 | 2.5082 | 2.3336 | 0.0240 | 0.0000 |
| replay | damped persistence | 3 | quadrant | 0 | 2.4992 | 2.1678 | 0.2582 | 0.0550 |
| replay | damped persistence | 3 | quadrant | 1 | 2.9175 | 2.2849 | 0.0629 | 0.0000 |
| replay | damped persistence | 3 | quadrant | 2 | 1.7909 | 1.4597 | 0.0258 | 0.0123 |
| replay | damped persistence | 3 | quadrant | 3 | 1.6099 | 1.2815 | 0.0000 | 0.0000 |
| replay | LightGBM | 1 | all | 0 | 1.6167 | 1.2951 | 0.0548 | 0.6846 |
| replay | LightGBM | 1 | month | 5 | 1.6167 | 1.2951 | 0.0548 | 0.6846 |
| replay | LightGBM | 1 | quadrant | 0 | 1.9086 | 1.5971 | 0.1154 | 0.7480 |
| replay | LightGBM | 1 | quadrant | 1 | 1.8036 | 1.4834 | 0.0734 | 0.5956 |
| replay | LightGBM | 1 | quadrant | 2 | 1.5627 | 1.2649 | 0.0304 | 0.4540 |
| replay | LightGBM | 1 | quadrant | 3 | 1.0571 | 0.8350 | 0.0000 | 0.0000 |
| replay | LightGBM | 2 | all | 0 | 2.1709 | 1.7360 | 0.0971 | 0.1955 |
| replay | LightGBM | 2 | month | 5 | 2.1709 | 1.7360 | 0.0971 | 0.1955 |
| replay | LightGBM | 2 | quadrant | 0 | 2.4866 | 2.1302 | 0.2563 | 0.2624 |
| replay | LightGBM | 2 | quadrant | 1 | 2.7212 | 2.1715 | 0.0963 | 0.0290 |
| replay | LightGBM | 2 | quadrant | 2 | 1.7195 | 1.3812 | 0.0358 | 0.0088 |
| replay | LightGBM | 2 | quadrant | 3 | 1.5191 | 1.2612 | 0.0000 | 0.0000 |
| replay | LightGBM | 3 | all | 0 | 2.2698 | 1.8265 | 0.0765 | 0.0052 |
| replay | LightGBM | 3 | month | 5 | 2.2684 | 1.7996 | 0.0844 | 0.0052 |
| replay | LightGBM | 3 | month | 6 | 2.2819 | 2.0693 | 0.0052 | 0.0000 |
| replay | LightGBM | 3 | quadrant | 0 | 2.5103 | 2.1918 | 0.2226 | 0.0071 |
| replay | LightGBM | 3 | quadrant | 1 | 2.9005 | 2.2952 | 0.0613 | 0.0000 |
| replay | LightGBM | 3 | quadrant | 2 | 1.8359 | 1.5296 | 0.0221 | 0.0000 |
| replay | LightGBM | 3 | quadrant | 3 | 1.5883 | 1.2896 | 0.0000 | 0.0000 |

## Feature importance

![Feature importance](feature_importance.png)
