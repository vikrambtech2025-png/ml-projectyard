import pandas as pd

def load_csv(file_path):
    try:
        df = pd.read_csv(file_path)
        return df
    except Exception as e:
        print(f"Error loading file: {e}")
        return None


def preview_data(df):
    print("\n📊 Dataset Preview:")
    print(df.head())

    print("\n📐 Shape (rows, cols):")
    print(df.shape)

    print("\n📋 Columns:")
    print(df.columns.tolist())

    print("\n🔍 Data Types:")
    print(df.dtypes)