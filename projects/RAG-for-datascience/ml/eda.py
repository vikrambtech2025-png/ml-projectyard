import pandas as pd

def check_missing_values(df):
    print("\n❗ Missing Values:")
    print(df.isnull().sum())


def summary_statistics(df):
    print("\n📊 Summary Statistics:")
    print(df.describe())


def correlation_analysis(df):
    print("\n🔗 Correlation Matrix:")
    numeric_df = df.select_dtypes(include=['number'])
    print(numeric_df.corr())


def run_eda(df):
    print("\n========== EDA REPORT ==========")
    
    check_missing_values(df)
    summary_statistics(df)
    correlation_analysis(df)
    
    print("\n=================================")