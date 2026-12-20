import os
import time
import re
import pyautogui
import speech_recognition as sr
import pyttsx3

# --- CONFIGURATION ---
# No API Key needed for this version!

# Initialize Voice
engine = pyttsx3.init()
engine.setProperty('rate', 160)

# Safety: Slam mouse to top-left corner to stop
pyautogui.FAILSAFE = True 

def speak(text):
    print(f"🤖 Jarvis (Offline): {text}")
    engine.say(text)
    engine.runAndWait()

# --- THE HANDS (Automation Tools) ---

def open_application(app_name):
    speak(f"Opening {app_name}")
    pyautogui.press('win')
    time.sleep(0.5)
    pyautogui.write(app_name)
    time.sleep(1.0)
    pyautogui.press('enter')

def send_whatsapp_message(contact_name, message):
    speak(f"Sending message to {contact_name}")
    
    # 1. Open WhatsApp
    os.system("start whatsapp:") 
    time.sleep(3.5) # Wait for app to load
    
    # 2. Search Contact
    pyautogui.hotkey('ctrl', 'f')
    time.sleep(0.5)
    
    # 3. Type Name
    pyautogui.write(contact_name)
    time.sleep(1.5) 
    pyautogui.press('enter') 
    time.sleep(0.5)
    
    # 4. Type Message and Send
    pyautogui.write(message)
    time.sleep(0.5)
    pyautogui.press('enter')
    
    speak("Message sent.")

# --- THE LOGIC BRAIN (Regex instead of AI) ---

def process_command_offline(text):
    text = text.lower()

    # PATTERN 1: Send WhatsApp Message
    # Matches: "send a whatsapp message to [name] saying [message]"
    # Matches: "send message to [name] saying [message]"
    whatsapp_pattern = r"send.*message to (.+?) saying (.+)"
    whatsapp_match = re.search(whatsapp_pattern, text)

    # PATTERN 2: Open Application
    # Matches: "open [app name]"
    open_pattern = r"open (.+)"
    open_match = re.search(open_pattern, text)

    if whatsapp_match:
        contact = whatsapp_match.group(1).strip()
        message = whatsapp_match.group(2).strip()
        send_whatsapp_message(contact, message)
        
    elif "stop" in text or "exit" in text:
        speak("Shutting down.")
        return False # Stop the loop
        
    elif open_match:
        app_name = open_match.group(1).strip()
        # Filter out common false positives if needed
        if app_name not in ["whatsapp"]: 
            open_application(app_name)
    
    else:
        print("Command not recognized. Try 'Open Notepad' or 'Send message to Shakti saying Hello'")
        
    return True # Continue the loop

# --- THE EARS ---

def start_listening():
    recognizer = sr.Recognizer()
    mic = sr.Microphone()
    
    speak("Offline Mode Activated. Listening...")

    while True:
        try:
            with mic as source:
                print("\n👂 Listening...")
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = recognizer.listen(source, timeout=5)

            text = recognizer.recognize_google(audio).lower()
            print(f"🗣️ You said: {text}")

            keep_running = process_command_offline(text)
            if not keep_running:
                break

        except sr.UnknownValueError:
            pass # Ignore silence
        except sr.RequestError:
            speak("Check your internet connection for speech recognition.")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    start_listening()