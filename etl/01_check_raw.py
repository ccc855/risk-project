import pandas as pd

DATA = r"C:\Users\cj\Desktop\risk-project\data\cs-training.csv"
df = pd.read_csv(DATA)

print("shape:", df.shape) #行列数
print("\ncolumns:", list(df.columns)) #全部列名
print("\nhead:")
print(df.head()) #前5行
print("\ninfo:")
df.info() #类型、非空数量、内存
print("\n各列缺失数量：")
print(df.isna().sum()) #每列缺失值个数
print("\n标签分布：")
print(df["SeriousDlqin2yrs"].value_counts())
print("\n标签占比：")
print(df["SeriousDlqin2yrs"].value_counts(normalize=True).round(4))
