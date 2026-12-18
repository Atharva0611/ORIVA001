# ORIVA 001 — Air Quality Residual Forecasting Evaluation Report

- **Generated:** 2026-12-07 13:01 UTC
- **Database Source:** `C:\final year project\ORIVIA OO1\data\oriva_8092.sqlite3` (`telemetry_snapshots`)
- **Evaluated Zones:** 45 stations / localities (75% chronological train / 25% out-of-sample holdout)
- **Active Residual Engine:** `XGBOOST_RESIDUAL`

## Aggregate Out-of-Sample Benchmark (Raw CAMS vs. ORIVA Residual ML)

| Metric | Raw Open-Meteo CAMS Baseline | ORIVA Residual ML Model | Net Improvement |
| :--- | :---: | :---: | :---: |
| **PM2.5 RMSE (µg/m³)** | 64.99 | **10.53** | **-83.8%** |
| **PM2.5 MAE (µg/m³)** | 34.09 | **2.72** | **-31.38 µg/m³** |
| **Coefficient of Determination (R²)** | — | **0.9857** | — |
| **CPCB NAQI Category Accuracy (%)** | 58.8% | **96.4%** | **+37.6%** |

## Per-Station Holdout Performance Table

| Station / Locality | Engine | Rows (Train/Test) | Raw CAMS RMSE | ML RMSE | Raw MAE | ML MAE | R² | Raw CPCB Cat Acc | ML CPCB Cat Acc |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| gavalinagar | XGBOOST_RESIDUAL | 37/13 | 1.86 | **0.06** | 1.83 | **0.03** | 0.9999 | 100.0% | **100.0%** |
| chennai | XGBOOST_RESIDUAL | 37/13 | 6.72 | **0.10** | 6.72 | **0.08** | 0.9855 | 100.0% | **100.0%** |
| guwahati | XGBOOST_RESIDUAL | 37/13 | 4.72 | **0.12** | 4.58 | **0.08** | 0.9998 | 100.0% | **100.0%** |
| nashik | XGBOOST_RESIDUAL | 37/13 | 6.38 | **0.14** | 6.34 | **0.12** | 0.9968 | 76.9% | **100.0%** |
| ahmedabad | XGBOOST_RESIDUAL | 37/13 | 1.31 | **0.17** | 1.30 | **0.13** | 0.9956 | 76.9% | **100.0%** |
| coimbatore | XGBOOST_RESIDUAL | 37/13 | 8.17 | **0.19** | 8.13 | **0.10** | 0.9813 | 100.0% | **100.0%** |
| aurangabad | XGBOOST_RESIDUAL | 37/13 | 7.09 | **0.20** | 7.08 | **0.16** | 0.9771 | 69.2% | **100.0%** |
| chandigarh | XGBOOST_RESIDUAL | 37/13 | 4.47 | **0.22** | 4.37 | **0.12** | 0.9998 | 100.0% | **100.0%** |
| hadapsar | XGBOOST_RESIDUAL | 37/13 | 10.86 | **0.22** | 10.48 | **0.18** | 0.9998 | 69.2% | **100.0%** |
| karve road | XGBOOST_RESIDUAL | 37/13 | 10.86 | **0.22** | 10.48 | **0.18** | 0.9998 | 69.2% | **100.0%** |
| kharadi | XGBOOST_RESIDUAL | 39/13 | 11.06 | **0.22** | 10.75 | **0.17** | 0.9998 | 69.2% | **100.0%** |
| kothrud | XGBOOST_RESIDUAL | 37/13 | 10.86 | **0.22** | 10.48 | **0.18** | 0.9998 | 69.2% | **100.0%** |
| wagholi | XGBOOST_RESIDUAL | 39/13 | 11.06 | **0.22** | 10.75 | **0.17** | 0.9997 | 69.2% | **100.0%** |
| wakad | XGBOOST_RESIDUAL | 37/13 | 9.61 | **0.24** | 9.35 | **0.16** | 0.9994 | 38.5% | **100.0%** |
| alandi | XGBOOST_RESIDUAL | 37/13 | 9.53 | **0.25** | 9.38 | **0.16** | 0.9993 | 76.9% | **100.0%** |
| chakan | XGBOOST_RESIDUAL | 37/13 | 9.53 | **0.25** | 9.38 | **0.16** | 0.9993 | 76.9% | **100.0%** |
| thergaon | XGBOOST_RESIDUAL | 38/13 | 1.22 | **0.25** | 1.15 | **0.13** | 0.9994 | 100.0% | **100.0%** |
| indore | XGBOOST_RESIDUAL | 37/13 | 7.28 | **0.27** | 7.20 | **0.22** | 0.9985 | 100.0% | **100.0%** |
| hinjewadi | XGBOOST_RESIDUAL | 37/13 | 11.67 | **0.33** | 11.35 | **0.25** | 0.9995 | 76.9% | **100.0%** |
| thiruvananthapuram | XGBOOST_RESIDUAL | 37/13 | 5.26 | **0.40** | 5.15 | **0.26** | 0.9463 | 100.0% | **100.0%** |
| bhopal | XGBOOST_RESIDUAL | 37/13 | 33.07 | **0.55** | 32.84 | **0.38** | 0.9962 | 0.0% | **100.0%** |
| nigadi | XGBOOST_RESIDUAL | 37/13 | 10.43 | **0.67** | 10.21 | **0.50** | 0.9966 | 53.8% | **100.0%** |
| sppu | XGBOOST_RESIDUAL | 38/13 | 3.37 | **0.76** | 3.13 | **0.28** | 0.9966 | 84.6% | **100.0%** |
| visakhapatnam | XGBOOST_RESIDUAL | 37/13 | 11.23 | **1.30** | 11.02 | **0.83** | 0.9949 | 84.6% | **100.0%** |
| bhosari | XGBOOST_RESIDUAL | 38/13 | 9.30 | **1.72** | 8.79 | **0.61** | 0.9745 | 76.9% | **92.3%** |
| pune | XGBOOST_RESIDUAL | 38/13 | 1.72 | **1.72** | 0.48 | **0.48** | 0.9786 | 100.0% | **100.0%** |
| jaipur | XGBOOST_RESIDUAL | 37/13 | 24.31 | **1.88** | 24.00 | **1.08** | 0.9737 | 15.4% | **92.3%** |
| shivajinagar | XGBOOST_RESIDUAL | 38/13 | 9.24 | **2.04** | 8.59 | **0.73** | 0.9814 | 76.9% | **100.0%** |
| katraj | XGBOOST_RESIDUAL | 38/13 | 10.51 | **2.32** | 9.78 | **0.83** | 0.9348 | 53.8% | **92.3%** |
| hyderabad | XGBOOST_RESIDUAL | 38/13 | 11.83 | **2.38** | 11.04 | **0.85** | 0.9794 | 76.9% | **100.0%** |
| pashan | XGBOOST_RESIDUAL | 38/13 | 11.47 | **2.38** | 10.75 | **0.89** | 0.9740 | 76.9% | **100.0%** |
| lucknow | XGBOOST_RESIDUAL | 37/13 | 67.41 | **2.43** | 66.20 | **2.08** | 0.9950 | 69.2% | **100.0%** |
| bhubaneswar | XGBOOST_RESIDUAL | 37/13 | 47.62 | **2.69** | 46.14 | **1.70** | 0.9952 | 38.5% | **100.0%** |
| bengaluru | XGBOOST_RESIDUAL | 38/13 | 13.78 | **3.15** | 12.99 | **2.40** | 0.9382 | 53.8% | **76.9%** |
| patna | XGBOOST_RESIDUAL | 37/13 | 91.62 | **3.92** | 90.41 | **2.70** | 0.9854 | 23.1% | **100.0%** |
| nagpur | XGBOOST_RESIDUAL | 37/13 | 60.37 | **5.04** | 59.32 | **3.49** | 0.9428 | 0.0% | **69.2%** |
| kanpur | XGBOOST_RESIDUAL | 37/13 | 64.65 | **5.22** | 63.95 | **4.26** | 0.9519 | 0.0% | **100.0%** |
| lohgaon | XGBOOST_RESIDUAL | 39/13 | 18.18 | **6.12** | 16.25 | **2.69** | 0.8872 | 61.5% | **100.0%** |
| mumbai | XGBOOST_RESIDUAL | 38/13 | 28.95 | **8.85** | 26.78 | **5.30** | 0.8953 | 23.1% | **84.6%** |
| noida | XGBOOST_RESIDUAL | 37/13 | 196.29 | **14.09** | 194.38 | **11.59** | 0.9009 | 0.0% | **100.0%** |
| gurugram | XGBOOST_RESIDUAL | 37/13 | 205.31 | **14.58** | 203.31 | **12.01** | 0.8996 | 0.0% | **100.0%** |
| ludhiana | XGBOOST_RESIDUAL | 37/13 | 79.45 | **15.05** | 76.65 | **14.30** | 0.8800 | 0.0% | **100.0%** |
| srinagar | XGBOOST_RESIDUAL | 38/13 | 44.44 | **20.11** | 39.07 | **15.46** | -1.2281 | 30.8% | **53.8%** |
| delhi | XGBOOST_RESIDUAL | 38/13 | 162.53 | **24.94** | 159.29 | **13.80** | 0.7943 | 0.0% | **84.6%** |
| kolkata | XGBOOST_RESIDUAL | 38/13 | 215.58 | **55.55** | 202.65 | **20.01** | 0.6854 | 7.7% | **92.3%** |
