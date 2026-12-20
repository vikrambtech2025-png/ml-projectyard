import datetime
import requests

def get_time():
    return "Current Time: " + str(datetime.datetime.now())

def web_search(query):
    try:
        url = f"https://api.duckduckgo.com/?q={query}&format=json"
        res = requests.get(url).json()

        if res.get("AbstractText"):
            return res["AbstractText"][:300]

        elif res.get("RelatedTopics"):
            return str(res["RelatedTopics"][0])[:300]

        else:
            return "No relevant web result found."

    except:
        return "Web search failed."