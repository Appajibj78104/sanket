from flask import Flask, render_template, request
import os
import string
import socket
import speech_recognition as sr
from deep_translator import GoogleTranslator
import warnings
import numpy as np
import io
import wave

warnings.filterwarnings("ignore", category=UserWarning)

app = Flask(__name__)

# Supported languages configuration
SUPPORTED_LANGUAGES = {
    'en-IN': {'name': 'English', 'code': 'en', 'display': 'English'},
    'hi-IN': {'name': 'Hindi', 'code': 'hi', 'display': 'हिंदी'},
    'kn-IN': {'name': 'Kannada', 'code': 'kn', 'display': 'ಕನ್ನಡ'},
    'te-IN': {'name': 'Telugu', 'code': 'te', 'display': 'తెలుగు'},
    'ta-IN': {'name': 'Tamil', 'code': 'ta', 'display': 'தமிழ்'},
    'mr-IN': {'name': 'Marathi', 'code': 'mr', 'display': 'मराठी'},
    'gu-IN': {'name': 'Gujarati', 'code': 'gu', 'display': 'ગુજરાતી'},
    'bn-IN': {'name': 'Bengali', 'code': 'bn', 'display': 'বাংলা'},
    'pa-IN': {'name': 'Punjabi', 'code': 'pa', 'display': 'ਪੰਜਾਬੀ'},
    'ml-IN': {'name': 'Malayalam', 'code': 'ml', 'display': 'മലയാളം'}
}

# Language detection patterns based on Unicode ranges
LANGUAGE_PATTERNS = {
    'hi': (0x0900, 0x097F),  # Devanagari (Hindi, Marathi)
    'kn': (0x0C80, 0x0CFF),  # Kannada
    'te': (0x0C00, 0x0C7F),  # Telugu
    'ta': (0x0B80, 0x0BFF),  # Tamil
    'gu': (0x0A80, 0x0AFF),  # Gujarati
    'bn': (0x0980, 0x09FF),  # Bengali
    'pa': (0x0A00, 0x0A7F),  # Gurmukhi (Punjabi)
    'ml': (0x0D00, 0x0D7F),  # Malayalam
}

def detect_language_by_script(text):
    """Detect language based on Unicode script ranges"""
    for char in text:
        char_code = ord(char)
        for lang, (start, end) in LANGUAGE_PATTERNS.items():
            if start <= char_code <= end:
                return lang
    return 'en'  # Default to English if no patterns match

def preprocess_audio(audio_data):
    """Apply audio preprocessing for better Indian language recognition"""
    try:
        # Convert AudioData to numpy array for processing
        audio_bytes = audio_data.get_wav_data()
        audio_io = io.BytesIO(audio_bytes)
        
        # Read wav data
        with wave.open(audio_io, 'rb') as wav_file:
            sample_rate = wav_file.getframerate()
            audio_frames = wav_file.readframes(-1)
            audio_array = np.frombuffer(audio_frames, dtype=np.int16)
        
        # Normalize audio levels (helps with varied microphone volumes)
        if len(audio_array) > 0:
            max_val = np.max(np.abs(audio_array))
            if max_val > 0:
                audio_array = audio_array.astype(np.float32) / max_val
                audio_array = (audio_array * 32767).astype(np.int16)
        
        # Basic noise reduction using simple filtering
        if len(audio_array) > 100:
            # Remove very quiet sections (likely background noise)
            threshold = np.percentile(np.abs(audio_array), 10)  # Bottom 10%
            mask = np.abs(audio_array) > threshold
            audio_array = audio_array * mask
        
        # Convert back to AudioData format
        processed_bytes = audio_array.tobytes()
        
        # Create new WAV file in memory
        output_io = io.BytesIO()
        with wave.open(output_io, 'wb') as wav_out:
            wav_out.setnchannels(1)  # Mono
            wav_out.setsampwidth(2)  # 16-bit
            wav_out.setframerate(sample_rate)
            wav_out.writeframes(processed_bytes)
        
        # Create new AudioData object
        processed_audio = sr.AudioData(output_io.getvalue(), sample_rate, 2)
        print("🔧 Audio preprocessing completed")
        return processed_audio
        
    except Exception as e:
        print(f"⚠️ Audio preprocessing failed: {e}")
        return audio_data  # Return original if preprocessing fails

def detect_transliterated_language(text):
    """Detect if transliterated text might be from a specific Indian language"""
    # Enhanced patterns for better detection
    kannada_patterns = [
        'chennagi', 'idira', 'iddira', 'hegiddira', 'giri', 'nna', 'lli', 'dheera', 
        'channagiri', 'yenu', 'yaak', 'onde', 'eradu', 'mooru', 'naanu', 'neenu'
    ]
    telugu_patterns = [
        'bagunnara', 'unnaru', 'ela', 'emiti', 'nnu', 'lla', 'gari', 'cheppu',
        'undhi', 'ledhu', 'okati', 'rendu', 'moodu', 'naaku', 'neeku'
    ]
    tamil_patterns = [
        'eppadi', 'irukku', 'nallirukka', 'enna', 'nna', 'lla', 'gal', 'sollu',
        'illa', 'aam', 'onnu', 'rendu', 'moonu', 'naanum', 'neeyum'
    ]
    hindi_patterns = [
        'kya', 'hai', 'mera', 'tumhara', 'kaise', 'kaisi', 'naam', 'kahan',
        'kab', 'kyun', 'ek', 'do', 'teen', 'main', 'tum', 'aap'
    ]
    
    text_lower = text.lower().replace(' ', '')
    
    # Calculate scores with weighted matching
    kannada_score = sum(2 if len(pattern) > 4 else 1 for pattern in kannada_patterns if pattern in text_lower)
    telugu_score = sum(2 if len(pattern) > 4 else 1 for pattern in telugu_patterns if pattern in text_lower)
    tamil_score = sum(2 if len(pattern) > 4 else 1 for pattern in tamil_patterns if pattern in text_lower)
    hindi_score = sum(2 if len(pattern) > 4 else 1 for pattern in hindi_patterns if pattern in text_lower)
    
    scores = {'kn': kannada_score, 'te': telugu_score, 'ta': tamil_score, 'hi': hindi_score}
    
    # Return language with highest score, or 'auto' if no clear winner
    max_score = max(scores.values())
    if max_score > 0:
        detected_lang = max(scores, key=scores.get)
        print(f"Pattern match scores: {scores}, detected: {detected_lang}")
        return detected_lang
    return 'auto'

gif_lst = [
    'good bye','goodbye','machine','magic','nail cutter','nail','hello','name','safe','calculator','google','kidnap','kite','knife','krishna','ball','balance','bag','balloon',
    'all the best', 'are you sick', 'any questions', 'are you angry', 'are you busy',
    'are you hungry', 'be careful', 'can we meet tomorrow', 'clean the room',
    'did you eat lunch', 'did you finish homework', 'do you go to office',
    'do you have money', 'do you want something to drink', 'do you watch tv',
    'dont worry', 'flower is beautiful', 'good afternoon', 'good morning',
    'good question', 'good evening', 'good night', 'happy journey',
    'what do you want tea or coffee', 'what is your name', 'how many people are in your family',
    'i am a clerk', 'i am bored', 'i am fine', 'i am sorry', 'i am thinking',
    'i am tired', 'i dont understand anything', 'i go to a theatre', 'i love to shop',
    'i had to say something but i forgot', 'i have a headache', 'i like pink colour',
    'lets go for lunch', 'my mother is a housewife', 'nice to meet you',
    'please dont smoke', 'open the door', 'call me later', 'please call the ambulance',
    'give me your pen', 'please wait for sometime', 'can i help you',
    'shall we go together tomorrow', 'sign language interpreter', 'sit down',
    'stand up', 'take care', 'there was a traffic jam', 'wait I am thinking',
    'what are you doing', 'what is the problem', 'what is todays date',
    'what does your father do', 'what is your job', 'what is your age',
    'what is your mobile number', 'what is your name', 'whats up',
    'when is your interview', 'when will we go', 'where do you live',
    'where is the bathroom', 'where is the police station', 'you are wrong'
]

alphabet_lst = list(string.ascii_lowercase)

def is_connected():
    try:
        socket.create_connection(("1.1.1.1", 80), 2).close()
        return True
    except:
        return False

@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")

@app.route("/favicon.ico")
def favicon():
    # Return a simple SVG favicon
    svg_content = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="32" height="32">
        <circle cx="16" cy="16" r="15" fill="#9f7aea"/>
        <path d="M12 10h8v2h-8zm0 4h8v2h-8zm0 4h6v2h-6z" fill="white"/>
        <circle cx="22" cy="22" r="3" fill="#38b2ac"/>
    </svg>'''
    
    from flask import Response
    return Response(svg_content, mimetype='image/svg+xml')

def try_language_recognition(recognizer, audio, lang_code):
    """Try to recognize speech in a specific language"""
    try:
        spoken_text = recognizer.recognize_google(audio, language=lang_code)
        print(f"Recognized speech ({lang_code}): {spoken_text}")
        return spoken_text
    except Exception as e:
        print(f"Recognition failed for {lang_code}: {e}")
        return None

def try_language_recognition_enhanced(recognizer, audio, lang_code, lang_short, priority):
    """Enhanced recognition with confidence scoring and multiple attempts"""
    try:
        # Attempt 1: Standard recognition
        spoken_text = recognizer.recognize_google(audio, language=lang_code, show_all=False)
        if not spoken_text:
            return None
            
        print(f"✅ Recognized ({lang_code}): {spoken_text}")
        
        # Calculate confidence score
        confidence = priority  # Base priority
        
        # Check for native script (higher confidence)
        script_detected = detect_language_by_script(spoken_text)
        native_script = script_detected != 'en' and any(ord(char) > 127 for char in spoken_text)
        
        if native_script:
            confidence += 0.3  # Bonus for native script
            print(f"📜 Native script detected in {lang_code}")
        
        # Check text length (longer = more confident)
        if len(spoken_text.split()) > 2:
            confidence += 0.1
        
        # Pattern matching bonus
        pattern_lang = detect_transliterated_language(spoken_text)
        if pattern_lang == lang_short:
            confidence += 0.2
            print(f"🎯 Pattern match for {lang_short}")
        
        return {
            'text': spoken_text,
            'language': script_detected if native_script else lang_short,
            'confidence': min(confidence, 1.0),  # Cap at 1.0
            'native_script': native_script,
            'lang_code': lang_code
        }
        
    except sr.UnknownValueError:
        print(f"❌ Could not understand audio in {lang_code}")
        return None
    except sr.RequestError as e:
        print(f"🔥 API error for {lang_code}: {e}")
        return None
    except Exception as e:
        print(f"⚠️ Unexpected error for {lang_code}: {e}")
        return None

def translate_text(text, source_lang, target_lang):
    """Translate text between languages with auto-detection fallback"""
    try:
        if source_lang == target_lang:
            return text
        
        # First try with specified source language
        translation = GoogleTranslator(source=source_lang, target=target_lang).translate(text)
        print(f"Translation {source_lang}->{target_lang}: {translation}")
        return translation
        
    except Exception as e:
        print(f"Translation error {source_lang}->{target_lang}: {e}")
        
        # Fallback: try with auto-detection
        try:
            translation = GoogleTranslator(source='auto', target=target_lang).translate(text)
            print(f"Auto-translation to {target_lang}: {translation}")
            return translation
        except Exception as e2:
            print(f"Auto-translation error to {target_lang}: {e2}")
            return "(Translation unavailable)"

@app.route("/translate", methods=["POST"])
def translate():
    recognizer = sr.Recognizer()
    
    # Enhanced parameters for better Indian language recognition
    # Optimize energy threshold for varied accent levels
    recognizer.energy_threshold = 300  # Lower for softer Indian accents
    recognizer.dynamic_energy_threshold = True  # Adapt to environment
    recognizer.dynamic_energy_adjustment_damping = 0.15  # Smooth adjustment
    recognizer.dynamic_energy_ratio = 1.5  # Sensitivity ratio
    
    # Optimize pause detection for complete sentences - MORE PATIENT SETTINGS
    recognizer.pause_threshold = 1.2  # Much longer pauses - wait for complete thoughts
    recognizer.phrase_threshold = 0.2  # Shorter minimum phrase length for quick start
    recognizer.non_speaking_duration = 0.8  # Longer silence tolerance before stopping
    
    recognized_text = ""
    detected_language = "en"
    translations = {}
    gif_path = None
    alphabet_paths = []

    if is_connected():
        with sr.Microphone() as source:
            # Optimize microphone settings for Indian accents
            print("🎤 Adjusting for ambient noise and Indian accents...")
            recognizer.adjust_for_ambient_noise(source, duration=1.2)
            
            # Multiple capture attempts for better accuracy - EXTENDED TIMING
            audio = None
            for attempt in range(3):  # Try up to 3 times
                try:
                    print(f"🎙️ Recording attempt {attempt + 1}/3...")
                    
                    # Much longer timeouts to allow complete sentences
                    timeout = 3 + attempt  # 3, 4, 5 seconds to start speaking
                    phrase_limit = 12 + (attempt * 3)  # 12, 15, 18 seconds for complete sentences
                    
                    print(f"⏱️ Waiting up to {timeout}s to start, {phrase_limit}s total for complete sentence...")
                    captured_audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_limit)
                    
                    # Apply audio preprocessing
                    processed_audio = preprocess_audio(captured_audio)
                    
                    # Check audio quality (basic volume check)
                    audio_bytes = processed_audio.get_wav_data()
                    audio_array = np.frombuffer(audio_bytes, dtype=np.int16)
                    avg_volume = np.mean(np.abs(audio_array))
                    
                    print(f"📊 Audio quality - Average volume: {avg_volume:.0f}")
                    
                    if avg_volume > 100:  # Minimum threshold for meaningful audio
                        audio = processed_audio
                        print("✅ Good quality audio captured!")
                        break
                    else:
                        print("🔉 Audio too quiet, retrying...")
                        
                except sr.WaitTimeoutError:
                    print(f"⏰ Timeout on attempt {attempt + 1}")
                    if attempt == 2:  # Last attempt
                        return render_template("index.html",
                                             english="⚠️ No speech detected after 3 attempts. Please speak louder and clearer.",
                                             hindi="🔊 3 कोशिशों के बाद कोई आवाज़ नहीं मिली। कृपया ज़ोर से और स्पष्ट बोलें।",
                                             detected_language="error")
                except Exception as e:
                    print(f"❌ Capture error on attempt {attempt + 1}: {e}")
            
            if not audio:
                return render_template("index.html",
                                     english="❌ Failed to capture audio. Please check your microphone.",
                                     hindi="🎤 ऑडियो कैप्चर नहीं हो सका। कृपया माइक्रोफ़ोन जांचें।",
                                     detected_language="error")

            # Enhanced multi-language recognition with confidence scoring
            recognition_attempts = [
                ('en-IN', 'en', 1.0),   # English priority for Indian accent
                ('hi-IN', 'hi', 0.9),   # Hindi high priority
                ('kn-IN', 'kn', 0.8),   # Kannada
                ('te-IN', 'te', 0.8),   # Telugu
                ('ta-IN', 'ta', 0.8),   # Tamil  
                ('mr-IN', 'mr', 0.7),   # Marathi
                ('gu-IN', 'gu', 0.7),   # Gujarati
                ('bn-IN', 'bn', 0.7),   # Bengali
            ]
            
            recognition_results = []
            
            print("🎯 Attempting recognition in multiple Indian languages...")
            for lang_code, lang_short, priority in recognition_attempts:
                result = try_language_recognition_enhanced(recognizer, audio, lang_code, lang_short, priority)
                if result:
                    recognition_results.append(result)
                    
                    # If we get native script with high confidence, use it immediately
                    if result['native_script'] and result['confidence'] > 0.8:
                        recognized_text = result['text']
                        detected_language = result['language']
                        print(f"🎯 High-confidence native script detected: {detected_language}")
                        break
            
            # Select best result based on confidence scoring
            if not recognized_text and recognition_results:
                best_result = max(recognition_results, key=lambda x: x['confidence'])
                recognized_text = best_result['text']
                detected_language = best_result['language']
                print(f"📊 Selected best result: {detected_language} (confidence: {best_result['confidence']:.2f})")
            
            # Store first successful recognition for fallback
            best_recognition = recognized_text if recognition_results else None
            best_confidence_lang = detected_language if recognition_results else 'en'
                
            # If we didn't find native script, use the best transliterated recognition
            if not recognized_text or detect_language_by_script(recognized_text) == 'en':
                if best_recognition:
                    recognized_text = best_recognition
                    
                    # Try pattern-based detection for transliterated text
                    pattern_detected = detect_transliterated_language(recognized_text)
                    print(f"Pattern-based detection: {pattern_detected}")
                    
                    if pattern_detected != 'auto':
                        detected_language = pattern_detected
                        print(f"Using pattern detection: {detected_language}")
                    else:
                        # Use the language that was most successful in recognition
                        detected_language = best_confidence_lang
                        print(f"Using recognition confidence: {detected_language}")
                else:
                    detected_language = 'en'
            
            if not recognized_text:
                return render_template("index.html", 
                                       english="Error: Could not recognize speech in any supported language.",
                                       hindi="कृपया फिर से कोशिश करें।",
                                       kannada="ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ।",
                                       telugu="దయచేసి మళ్లీ ప్రయత్నించండి।")

            # Generate translations to major Indian languages
            target_languages = ['en', 'hi', 'kn', 'te', 'ta', 'mr']
            
            # For transliterated text or uncertain detection, use 'auto' source
            source_for_translation = detected_language
            if detect_language_by_script(recognized_text) == 'en' and detected_language != 'en':
                # This is likely transliterated text, use auto-detection
                source_for_translation = 'auto'
                print(f"Using auto-detection for translation due to transliteration")
            
            for target_lang in target_languages:
                if target_lang != detected_language:
                    translations[target_lang] = translate_text(recognized_text, source_for_translation, target_lang)
                else:
                    translations[target_lang] = recognized_text
    else:
        # Offline mode - limited to English only
        with sr.Microphone() as source:
            audio = recognizer.listen(source)
            try:
                recognized_text = recognizer.recognize_sphinx(audio)
                detected_language = "en"
                translations = {
                    'en': recognized_text,
                    'hi': "(Offline mode - translation unavailable)",
                    'kn': "(Offline mode - translation unavailable)",
                    'te': "(Offline mode - translation unavailable)",
                    'ta': "(Offline mode - translation unavailable)",
                    'mr': "(Offline mode - translation unavailable)"
                }
            except:
                return render_template("index.html", 
                                       english="Error recognizing in offline mode.",
                                       hindi="ऑफ़लाइन मोड में त्रुटि।")

    # Use English text for GIF matching (for backward compatibility)
    english_for_gif = translations.get('en', recognized_text)
    cleaned_text = english_for_gif.lower().translate(str.maketrans('', '', string.punctuation))

    if cleaned_text in gif_lst:
        gif_file = f"Indian_Speech_Language_GIFS/{cleaned_text}.gif"
        if os.path.exists(os.path.join("static", gif_file)):
            gif_path = gif_file
    else:
        for char in cleaned_text:
            if char in alphabet_lst:
                img_file = f"Alphabets/{char}.jpg"
                if os.path.exists(os.path.join("static", img_file)):
                    alphabet_paths.append(img_file)

    return render_template("index.html",
                           english=translations.get('en', ''),
                           hindi=translations.get('hi', ''),
                           kannada=translations.get('kn', ''),
                           telugu=translations.get('te', ''),
                           tamil=translations.get('ta', ''),
                           marathi=translations.get('mr', ''),
                           detected_language=detected_language,
                           original_text=recognized_text,
                           gif_path=gif_path,
                           alphabet_paths=alphabet_paths)

if __name__ == "__main__":
    app.run(debug=True)
