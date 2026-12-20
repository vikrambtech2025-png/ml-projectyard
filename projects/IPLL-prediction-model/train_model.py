import pandas as pd
import numpy as np
import pickle
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from xgboost import XGBClassifier

# -------------------------------
# LOAD DATA
# -------------------------------
df = pd.read_csv("data/IPL.csv", low_memory=False)

# -------------------------------
# CONVERT TO MATCH LEVEL
# -------------------------------
df = df.drop_duplicates(subset=["match_id"])

df = df[[
    "match_id",
    "batting_team",
    "bowling_team",
    "toss_winner",
    "toss_decision",
    "venue",
    "city",
    "match_won_by"
]]

df.columns = [
    "match_id",
    "team1",
    "team2",
    "toss_winner",
    "toss_decision",
    "venue",
    "city",
    "winner"
]

df.dropna(inplace=True)

# -------------------------------
# FEATURE ENGINEERING
# -------------------------------

# Win rate
team_wins = df["winner"].value_counts().to_dict()
team_matches = pd.concat([df["team1"], df["team2"]]).value_counts().to_dict()

def win_rate(team):
    return team_wins.get(team, 0) / team_matches.get(team, 1)

df["team1_win_rate"] = df["team1"].apply(win_rate)
df["team2_win_rate"] = df["team2"].apply(win_rate)

# Toss advantage
df["toss_win"] = (df["toss_winner"] == df["winner"]).astype(int)

# Head-to-head
def h2h(row):
    t1, t2 = row["team1"], row["team2"]
    matches = df[((df["team1"] == t1) & (df["team2"] == t2)) |
                 ((df["team1"] == t2) & (df["team2"] == t1))]
    if len(matches) == 0:
        return 0.5
    wins = (matches["winner"] == t1).sum()
    return wins / len(matches)

df["h2h"] = df.apply(h2h, axis=1)

# Venue advantage
venue_total = df.groupby("venue").size().to_dict()

def venue_adv(row):
    v = row["venue"]
    t = row["team1"]
    wins = len(df[(df["venue"] == v) & (df["winner"] == t)])
    return wins / venue_total.get(v, 1)

df["venue_adv"] = df.apply(venue_adv, axis=1)

# Recent form
df["recent_form"] = 0.5
for i in range(len(df)):
    team = df.iloc[i]["team1"]
    past = df.iloc[:i]
    recent = past[(past["team1"] == team) | (past["team2"] == team)].tail(5)
    if len(recent) > 0:
        wins = (recent["winner"] == team).sum()
        df.at[i, "recent_form"] = wins / len(recent)

# -------------------------------
# ENCODING
# -------------------------------
encoders = {}

for col in ["team1","team2","toss_winner","toss_decision","venue","city","winner"]:
    le = LabelEncoder()
    df[col] = le.fit_transform(df[col])
    encoders[col] = le

# -------------------------------
# MODEL DATA
# -------------------------------
X = df.drop(["winner", "match_id"], axis=1)
y = df["winner"]

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# -------------------------------
# MODEL
# -------------------------------
model = XGBClassifier(
    n_estimators=300,
    learning_rate=0.05,
    max_depth=6,
    subsample=0.8,
    colsample_bytree=0.8,
    eval_metric='mlogloss'
)

model.fit(X_train, y_train)

# -------------------------------
# SAVE
# -------------------------------
pickle.dump(model, open("models/model.pkl", "wb"))
pickle.dump(encoders, open("models/encoders.pkl", "wb"))
pickle.dump(list(X.columns), open("models/features.pkl", "wb"))

# -------------------------------
# RESULT
# -------------------------------
print("✅ Model trained successfully")
print("Accuracy:", model.score(X_test, y_test))