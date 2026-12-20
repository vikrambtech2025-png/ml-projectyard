# Machine Learning Models

A collection of ML experiments — classification, regression, and recommendation models with training notebooks, trained artifacts, and a runnable recommendation app.

## Included models

| Model | Notebook / Script | Data |
|---|---|---|
| Blood Transfusion Prediction | `blood transfusion MLmodel.ipynb` · `BLOOD TRANSFUSION ML MODEL.py` | Transfusion records |
| Movie Recommendation | `movie recomendation/MOVIE__RECOMENDATION.ipynb` · `movie recomendation/app.py` | TMDB (`tmdb_5000_movies.csv`) |
| SMS Spam Classifier | `sms spam classifyer.ipynb` | `spam.csv` (SMS messages) |
| Student Score Prediction | `mlmodels/student.ipynb` | `exam_score_predictions.csv` |

Trained artifacts are shipped with the repo: `model.pkl`, `movies.pkl`, `movies_dict.pkl`, and `vectorizer.pkl`.

## Run the movie recommendation app

```bash
pip install -r requirements.txt
python "movie recomendation/app.py"
```

## Explore the notebooks

```bash
jupyter notebook
```

Pick any notebook and run cells top-to-bottom to reproduce the training pipeline.

## License

No license specified — for learning/reference use.