"""Dictée sur le téléphone : la reconnaissance vocale d'Android transcrit, l'app tape.

Le Player Pop (Android TV, pas Google TV) ignore la voix envoyée par le protocole de
télécommande (testé le 25/09/2026) : on transcrit donc sur le téléphone, avec la fenêtre
de dictée Google (RecognizerIntent), puis le texte est tapé dans le champ de la TV.
C'est l'app Google qui écoute : pas d'autorisation micro à demander pour notre app.
"""

from __future__ import annotations

REQUEST_CODE = 4242


def start_dictation(on_result) -> None:
    """Ouvre la dictée Google ; on_result(texte) ou on_result(None) si annulée / rien compris.

    on_result est appelé depuis le thread Android : le rediriger vers la boucle Kivy.
    """
    from android import activity
    from jnius import autoclass

    Intent = autoclass("android.content.Intent")
    RecognizerIntent = autoclass("android.speech.RecognizerIntent")
    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    Activity = autoclass("android.app.Activity")

    def on_activity_result(request_code, result_code, data):
        if request_code != REQUEST_CODE:
            return
        activity.unbind(on_activity_result=on_activity_result)
        text = None
        if result_code == Activity.RESULT_OK and data is not None:
            results = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
            if results is not None and results.size() > 0:
                text = results.get(0)
        on_result(text)

    intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
    intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
    intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "fr-FR")
    intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Dis ta recherche…")
    activity.bind(on_activity_result=on_activity_result)
    PythonActivity.mActivity.startActivityForResult(intent, REQUEST_CODE)
