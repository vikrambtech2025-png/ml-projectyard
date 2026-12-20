import os
port = int(os.environ.get("PORT", 8501))
import streamlit as st
import pickle
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

# -------------------------------
# LOAD MODEL
# -------------------------------
model = pickle.load(open("models/model.pkl","rb"))
encoders = pickle.load(open("models/encoders.pkl","rb"))
features = pickle.load(open("models/features.pkl","rb"))

st.title("🏏 IPL Predictor (Advanced AI)")

teams = encoders["team1"].classes_
venues = encoders["venue"].classes_
cities = encoders["city"].classes_

# -------------------------------
# INPUT UI
# -------------------------------
team1 = st.selectbox("Team 1", teams)
team2 = st.selectbox("Team 2", teams)
toss_winner = st.selectbox("Toss Winner", teams)
toss_decision = st.selectbox("Decision", ["bat","field"])
venue = st.selectbox("Venue", venues)
city = st.selectbox("City", cities)

# -------------------------------
# PREDICTION
# -------------------------------
if st.button("Predict Winner"):

    def encode(col,val):
        return encoders[col].transform([val])[0]

    data = {
        "team1": encode("team1",team1),
        "team2": encode("team2",team2),
        "toss_winner": encode("toss_winner",toss_winner),
        "toss_decision": encode("toss_decision",toss_decision),
        "venue": encode("venue",venue),
        "city": encode("city",city),

        # Estimated dynamic features
        "team1_win_rate": 0.6,
        "team2_win_rate": 0.5,
        "toss_win": 0,
        "h2h": 0.5,
        "venue_adv": 0.5,
        "recent_form": 0.6
    }

    X = pd.DataFrame([data])[features]

    pred = model.predict(X)[0]
    prob = model.predict_proba(X).max()

    winner = encoders["winner"].inverse_transform([pred])[0]

    st.success(f"🏆 Predicted Winner: {winner}")
    st.info(f"Confidence: {round(prob*100,2)}%")

    # -------------------------------
    # 📊 PROBABILITY GRAPH
    # -------------------------------
    probs = model.predict_proba(X)[0]
    labels = encoders["winner"].classes_

    prob_df = pd.DataFrame({
        "Team": labels,
        "Probability": probs
    }).sort_values(by="Probability", ascending=False)

    st.subheader("📈 Winning Probability")

    plt.figure(figsize=(10,5))
    sns.barplot(x="Probability", y="Team", data=prob_df)
    st.pyplot(plt)

# -------------------------------
# 📊 FEATURE IMPORTANCE
# -------------------------------
st.subheader("📊 Feature Importance")

importance_df = pd.DataFrame({
    "Feature": features,
    "Importance": model.feature_importances_
}).sort_values(by="Importance", ascending=False)

plt.figure(figsize=(10,6))
sns.barplot(x="Importance", y="Feature", data=importance_df)
st.pyplot(plt)

# -------------------------------
# 🔥 HEATMAP
# -------------------------------
st.subheader("🔥 Feature Correlation")

numeric_df = pd.DataFrame(columns=features)
for f in features:
    numeric_df[f] = [0]

plt.figure(figsize=(8,6))
sns.heatmap(numeric_df.corr(), annot=True, cmap="coolwarm")
st.pyplot(plt)