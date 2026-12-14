#固定随机种子抽取2万客户，保存为中间样本文件，供后续拆表入库复用
import pandas as pd

#原始宽表路径
RAW = r"C:\Users\cj\Desktop\risk-project\data\cs-training.csv"

#抽样后中间文件的保存路径
SAMPLE = r"C:\Users\cj\Desktop\risk-project\data\sample_20k.csv"

SAMPLE_SIZE = 20000
RANDOM_SEED = 42

#1.读入原始数据
df = pd.read_csv(RAW)

#2.随机抽样
sample = df.sample(n=SAMPLE_SIZE, random_state=RANDOM_SEED, replace=False)

#3.重置行号
sample = sample.reset_index(drop=True)

#4.保存为中间文件
sample.to_csv(SAMPLE, index=False, encoding="utf-8-sig")

#5.核对抽样结果：打印样本规模和标签分布，确认样本没有明显走样
print("样本规模：", sample.shape)
print("标签分布：")
print(sample["SeriousDlqin2yrs"].value_counts())
print("标签占比：")
print(sample["SeriousDlqin2yrs"].value_counts(normalize=True).round(4))
