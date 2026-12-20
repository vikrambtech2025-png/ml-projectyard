import speech_recognition as sr
import webbrowser
import playsound3
import os
from time import ctime
from gtts import gTTS
import random

r = sr.Recognizer()


def speak(text):
    tts = gTTS(text=text, lang='en')
    r = random.randint(1, 10000000)
    audio_file = 'audio-' + str(r) + '.mp3'
    tts.save(audio_file)
    playsound3.playsound(audio_file)
    os.remove(audio_file)


def record_audio(ask=False):
    with sr.Microphone() as source:
        if ask:
            speak(ask)
        audio = r.listen(source)
        voice_data = ''
        try:
            voice_data = r.recognize_google(audio)
        except sr.UnknownValueError:
            speak('Sorry, I could not understand you properly')
        except sr.RequestError:
            speak('Sorry, my speech service is down.')
        return voice_data


def respond(voice_data):
    if 'what is your name' in voice_data:
        speak('My name is Vikxo')
    elif 'what is my name' in voice_data:
        speak('your name is vikram')
        
    elif 'what time is it' in voice_data:
        speak(ctime())
    elif 'search' in voice_data:
        search = record_audio('What do you want to search for?')
        url = 'https://google.com/search?q=' + search
        webbrowser.get().open(url)
        speak('Here is what I found for ' + search)
    elif 'find location' in voice_data:
        location = record_audio('What location do you want to search?')
        url = 'https://google.nl/maps/place/' + location + '/&amp'
        webbrowser.get().open(url)
        speak('Here is what I found for ' + location)
    elif 'exit' in voice_data:
        speak('Goodbye!')
        exit()


speak('How can I help you?')
while True:
    voice_data = record_audio() 
    respond(voice_data)
 