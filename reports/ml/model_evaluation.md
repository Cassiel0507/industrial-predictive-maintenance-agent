# AI4I machine-failure model evaluation

## Dataset and split

- Input: `ai4i2020.csv` (10,000 observations).
- Target: original binary `Machine failure`; failure-mode labels were not reconciled
  with it.
- Inputs: product type, five original point-wise sensors, temperature difference,
  and estimated mechanical power. UDI, Product ID, target labels, and failure
  indicators are not model inputs. No row order or historical window features are
  used.
- Stratified split: 8,500 development rows
  (85.0%) and
  1,500 untouched test rows
  (15.0%); random state 42.
- Development class counts: `{'negative': 8212, 'positive': 288, 'total': 8500}`.
- Untouched test class counts: `{'negative': 1449, 'positive': 51, 'total': 1500}`.

## Cross-validation model comparison

Five-fold `StratifiedKFold(shuffle=True, random_state=42)` was run only on the
development set. Each fold fits imputation, encoding, scaling (for logistic
regression), and the classifier inside one pipeline. XGBoost class imbalance is
computed from that fold's training labels only. Values below are fold means and
sample standard deviations; Average Precision is the primary ranking metric.

| model | precision_mean | precision_std | recall_mean | recall_std | f1_mean | f1_std | average_precision_mean | average_precision_std | roc_auc_mean | roc_auc_std | accuracy_mean | accuracy_std |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dummy_classifier | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.033882352941176475 | 0.00032218973970892087 | 0.5 | 0.0 | 0.9661176470588236 | 0.00032218973970887143 |
| logistic_regression | 0.16065249607144239 | 0.010109632626431136 | 0.8091954022988505 | 0.03955293331443161 | 0.26798076755778516 | 0.015260243639440101 | 0.4828391817994663 | 0.05064722865767617 | 0.9182623488229602 | 0.011296235654526348 | 0.85 | 0.008635246032884212 |
| random_forest | 0.927684443216358 | 0.025720227195392995 | 0.7012704174228674 | 0.02438449336218925 | 0.7982867337585408 | 0.014230835686818604 | 0.8618022838446091 | 0.019803244005813778 | 0.9764873706437994 | 0.014608202135376218 | 0.9879999999999999 | 0.0007892004626469536 |
| xgboost | 0.6466482847441751 | 0.027524186047955104 | 0.8298850574712644 | 0.01403619590092753 | 0.7266910760432956 | 0.020765595348652948 | 0.8476946488794402 | 0.01990989897184766 | 0.9787897595175161 | 0.012761542581369025 | 0.9788235294117648 | 0.0019509557590326047 |

### Individual validation folds

| model | fold | training_rows | validation_rows | training_class_counts | validation_class_counts | true_negative | false_positive | false_negative | true_positive | precision | recall | f1 | average_precision | roc_auc | accuracy | scale_pos_weight |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dummy_classifier | 1 | 6800 | 1700 | {"negative": 6569, "positive": 231, "total": 6800} | {"negative": 1643, "positive": 57, "total": 1700} | 1643 | 0 | 57 | 0 | 0.0 | 0.0 | 0.0 | 0.033529411764705884 | 0.5 | 0.9664705882352941 | — |
| dummy_classifier | 2 | 6800 | 1700 | {"negative": 6569, "positive": 231, "total": 6800} | {"negative": 1643, "positive": 57, "total": 1700} | 1643 | 0 | 57 | 0 | 0.0 | 0.0 | 0.0 | 0.033529411764705884 | 0.5 | 0.9664705882352941 | — |
| dummy_classifier | 3 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1642 | 0 | 58 | 0 | 0.0 | 0.0 | 0.0 | 0.03411764705882353 | 0.5 | 0.9658823529411765 | — |
| dummy_classifier | 4 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1642 | 0 | 58 | 0 | 0.0 | 0.0 | 0.0 | 0.03411764705882353 | 0.5 | 0.9658823529411765 | — |
| dummy_classifier | 5 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1642 | 0 | 58 | 0 | 0.0 | 0.0 | 0.0 | 0.03411764705882353 | 0.5 | 0.9658823529411765 | — |
| logistic_regression | 1 | 6800 | 1700 | {"negative": 6569, "positive": 231, "total": 6800} | {"negative": 1643, "positive": 57, "total": 1700} | 1379 | 264 | 10 | 47 | 0.15112540192926044 | 0.8245614035087719 | 0.2554347826086957 | 0.4823452621370013 | 0.9297391378629166 | 0.8388235294117647 | — |
| logistic_regression | 2 | 6800 | 1700 | {"negative": 6569, "positive": 231, "total": 6800} | {"negative": 1643, "positive": 57, "total": 1700} | 1398 | 245 | 9 | 48 | 0.16382252559726962 | 0.8421052631578947 | 0.2742857142857143 | 0.5328572486801015 | 0.9176837406968426 | 0.8505882352941176 | — |
| logistic_regression | 3 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1412 | 230 | 9 | 49 | 0.17562724014336917 | 0.8448275862068966 | 0.29080118694362017 | 0.504580948611491 | 0.9296379520349447 | 0.8594117647058823 | — |
| logistic_regression | 4 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1413 | 229 | 14 | 44 | 0.16117216117216118 | 0.7586206896551724 | 0.26586102719033233 | 0.39849074245936744 | 0.9064534419757235 | 0.8570588235294118 | — |
| logistic_regression | 5 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1390 | 252 | 13 | 45 | 0.15151515151515152 | 0.7758620689655172 | 0.2535211267605634 | 0.49592170710937006 | 0.907797471544374 | 0.8441176470588235 | — |
| random_forest | 1 | 6800 | 1700 | {"negative": 6569, "positive": 231, "total": 6800} | {"negative": 1643, "positive": 57, "total": 1700} | 1641 | 2 | 19 | 38 | 0.95 | 0.6666666666666666 | 0.7835051546391752 | 0.8517140186296644 | 0.971222944763003 | 0.9876470588235294 | — |
| random_forest | 2 | 6800 | 1700 | {"negative": 6569, "positive": 231, "total": 6800} | {"negative": 1643, "positive": 57, "total": 1700} | 1641 | 2 | 17 | 40 | 0.9523809523809523 | 0.7017543859649122 | 0.8080808080808081 | 0.8794741286990378 | 0.9838282559716394 | 0.9888235294117647 | — |
| random_forest | 3 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1639 | 3 | 16 | 42 | 0.9333333333333333 | 0.7241379310344828 | 0.8155339805825242 | 0.8646575161301164 | 0.989510269225923 | 0.9888235294117647 | — |
| random_forest | 4 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1638 | 4 | 18 | 40 | 0.9090909090909091 | 0.6896551724137931 | 0.7843137254901961 | 0.8799491992485827 | 0.9845646604225293 | 0.9870588235294118 | — |
| random_forest | 5 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1637 | 5 | 16 | 42 | 0.8936170212765957 | 0.7241379310344828 | 0.8 | 0.8332165565156437 | 0.9533107228359025 | 0.9876470588235294 | — |
| xgboost | 1 | 6800 | 1700 | {"negative": 6569, "positive": 231, "total": 6800} | {"negative": 1643, "positive": 57, "total": 1700} | 1612 | 31 | 10 | 47 | 0.6025641025641025 | 0.8245614035087719 | 0.6962962962962963 | 0.8325904946944448 | 0.9827070720013668 | 0.9758823529411764 | 28.437229437229437 |
| xgboost | 2 | 6800 | 1700 | {"negative": 6569, "positive": 231, "total": 6800} | {"negative": 1643, "positive": 57, "total": 1700} | 1619 | 24 | 9 | 48 | 0.6666666666666666 | 0.8421052631578947 | 0.7441860465116279 | 0.8350765050051558 | 0.9779286926994906 | 0.9805882352941176 | 28.437229437229437 |
| xgboost | 3 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1615 | 27 | 10 | 48 | 0.64 | 0.8275862068965517 | 0.7218045112781954 | 0.8785616653929892 | 0.9915998151959343 | 0.9782352941176471 | 28.565217391304348 |
| xgboost | 4 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1617 | 25 | 11 | 47 | 0.6527777777777778 | 0.8103448275862069 | 0.7230769230769231 | 0.8570891931413143 | 0.9839976479482548 | 0.9788235294117648 | 28.565217391304348 |
| xgboost | 5 | 6800 | 1700 | {"negative": 6570, "positive": 230, "total": 6800} | {"negative": 1642, "positive": 58, "total": 1700} | 1618 | 24 | 9 | 49 | 0.6712328767123288 | 0.8448275862068966 | 0.7480916030534351 | 0.8351553861632973 | 0.9577155697425344 | 0.9805882352941176 | 28.565217391304348 |

## Model selection and threshold

Selected **random_forest** by highest mean cross-validation Average
Precision. Ties are resolved by mean F1, then mean ROC-AUC, then candidate order.
The decision threshold **0.40** was selected by F1,
then precision, then higher threshold using only the selected model's out-of-fold
development probabilities. It was not tuned on the test data.

## Final untouched test-set results

After selection, the selected pipeline was refit on all development rows and
evaluated once on the untouched test set at threshold 0.40.

| precision | recall | f1 | average_precision | roc_auc | accuracy |
| --- | --- | --- | --- | --- | --- |
| 0.9019607843137255 | 0.9019607843137255 | 0.9019607843137255 | 0.9225073450661888 | 0.969701890418003 | 0.9933333333333333 |

Confusion matrix (rows: actual 0/1; columns: predicted 0/1):

```text
[1444, 5]
[5, 46]
```

The test metrics are separate from cross-validation and were not used for model or
threshold selection. The fitted preprocessing-and-model pipeline is saved as
`machine_failure_pipeline.joblib`; its settings and metrics are in
`model_metadata.json`.

## Charts

- `charts/cross_validation_pr_auc.png`
- `charts/development_threshold_analysis.png`
- `charts/final_test_confusion_matrix.png`

Generated from the local dataset only; no external API or cloud service was used.

