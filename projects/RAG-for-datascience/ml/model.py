from sklearn.model_selection import train_test_split
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_squared_error, r2_score


def train_model(df, target_column="profit"):
    print("\n🤖 Training ML Model...")

    # Select numeric columns only
    df_numeric = df.select_dtypes(include=['number'])

    if target_column not in df_numeric.columns:
        print(f"Target column '{target_column}' not found!")
        return None

    # Features (X) and target (y)
    X = df_numeric.drop(columns=[target_column])
    y = df_numeric[target_column]

    # Train-test split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    # Model
    model = LinearRegression()
    model.fit(X_train, y_train)

    # Predictions
    y_pred = model.predict(X_test)

    # Evaluation
    mse = mean_squared_error(y_test, y_pred)
    r2 = r2_score(y_test, y_pred)

    print("\n📈 Model Performance:")
    print("MSE:", mse)
    print("R2 Score:", r2)

    return model