"""L'écran de démonstration de l'agent Calorvia : un client Chainlit de son API.

D'abord l'API, à la racine du dépôt :   uv run calorvia-t2sql-api
puis l'écran, dans demo/ :              uv run chainlit run app.py --port 8500

Chaque question part à l'API avec trace. Les étapes de l'agent remplissent en direct le panneau
Détails (élément Details) ; sous la réponse, l'élément Statut dit ce que fait l'agent, puis le bilan.
Le panneau s'ouvre à chaque question, sauf si l'utilisateur l'a fermé : il reste alors fermé,
et le bouton « Voir le détail » le rouvre.
"""
import asyncio
import os
from contextlib import aclosing

import chainlit as cl

from agent_client import AgentError, ask_agent
from details import Turn

API_URL = os.environ.get('CALORVIA_API_URL', 'http://127.0.0.1:9000/v1/chat/completions')

# Les questions de la directrice financière, dans l'énoncé, et celle de la maquette
STARTERS = [
    ("Chiffre d'affaires de mars", "Quel est le chiffre d'affaires net facturé (HT) de mars 2026 ?"),
    ("Stock d'Aéris 12", "Combien d'Aéris 12 avons-nous en stock ?"),
    ('Comptabilité et paie', 'Les charges de personnel de la comptabilité correspondent-elles à la paie ?'),
    ('Créances clients', "Quel client nous doit le plus d'argent ?"),
]


@cl.set_starters
async def starters(user=None):
    return [cl.Starter(label=label, message=message) for label, message in STARTERS]


@cl.on_chat_start
async def start():
    cl.user_session.set('history', [])      # l'historique, renvoyé à l'API à chaque question
    cl.user_session.set('turns', {})        # id d'une question -> son suivi (Turn) et ses deux éléments
    cl.user_session.set('shown', None)      # la question dont le panneau montre le détail
    cl.user_session.set('last', None)       # la dernière question montrée : son élément est encore dans la page
    cl.user_session.set('closed', False)    # l'utilisateur a fermé le panneau : il reste fermé
    cl.user_session.set('version', 0)


# --- 1. Le statut et le panneau ---

async def _send_status(entry: dict) -> None:
    turn = entry['turn']
    entry['statut'].props = turn.status_props(panel_open=cl.user_session.get('shown') == turn.id)
    await entry['statut'].update()


async def _send_panel(entry: dict) -> None:
    """Le panneau, avec le détail à jour. Une clé neuve à chaque envoi : avec la même clé,
    Chainlit garde le contenu déjà affiché. L'id de l'élément, lui, ne change pas."""
    version = cl.user_session.get('version') + 1
    cl.user_session.set('version', version)
    entry['details'].props = entry['turn'].details_props()
    await cl.ElementSidebar.set_elements([entry['details']], key=f'details-{version}')


async def refresh(entry: dict) -> None:
    """L'état d'une question, envoyé à l'écran : son statut, et le panneau s'il la montre."""
    await _send_status(entry)
    if cl.user_session.get('shown') == entry['turn'].id:
        await _send_panel(entry)


async def open_panel(entry: dict) -> None:
    previous = cl.user_session.get('turns').get(cl.user_session.get('last'))
    if previous and previous is not entry:
        # Le front de Chainlit ouvre le panneau sur tous les éléments « side » qu'il connaît :
        # on retire le détail de la question précédente, pour ne pas les empiler.
        await previous['details'].remove()
    cl.user_session.set('shown', entry['turn'].id)
    cl.user_session.set('last', entry['turn'].id)
    cl.user_session.set('closed', False)
    await _send_panel(entry)
    await _send_status(entry)
    if previous and previous is not entry:
        await _send_status(previous)       # son bouton redevient « Voir le détail »


async def close_panel() -> None:
    previous = cl.user_session.get('turns').get(cl.user_session.get('shown'))
    cl.user_session.set('shown', None)
    cl.user_session.set('closed', True)
    await cl.ElementSidebar.set_elements([])
    if previous:
        await _send_status(previous)


@cl.action_callback('toggle_details')
async def toggle_details(action: cl.Action):
    """Le bouton sous une réponse : « Voir le détail » ou « Masquer le détail »."""
    entry = cl.user_session.get('turns').get(action.payload.get('turn'))
    if entry is None:
        return
    if cl.user_session.get('shown') == entry['turn'].id:
        await close_panel()
    else:
        await open_panel(entry)


@cl.action_callback('details_closed')
async def details_closed(action: cl.Action):
    """Details.jsx signale qu'il a disparu de l'écran : l'utilisateur a fermé le panneau."""
    if action.payload.get('turn') == cl.user_session.get('shown'):
        await close_panel()


@cl.on_stop
async def on_stop():
    """Chainlit écrit « Task manually stopped. », en anglais et en dur : on le retire,
    le statut de la question dit déjà « Arrêtée à … »."""
    for message in cl.chat_context.get():
        if message.content == 'Task manually stopped.':
            await message.remove()


# --- 2. Une question ---

async def _show(answer: cl.Message, turn: Turn) -> None:
    """Le texte de la réponse, à jour : la suite seulement, ou le tout quand un passage déjà affiché disparaît
    (le titre du bloc SQL, une phrase écrite avant un appel d'outil)."""
    text = turn.shown()
    if text.startswith(answer.content):
        await answer.stream_token(text[len(answer.content):])
    else:
        answer.content = text
        await answer.update()


@cl.on_message
async def on_message(message: cl.Message):
    history = cl.user_session.get('history')
    history.append({'role': 'user', 'content': message.content})
    turn = Turn(message.content)
    entry = {
        'turn': turn,
        'statut': cl.CustomElement(name='Statut', props=turn.status_props(False), display='inline'),
        'details': cl.CustomElement(name='Details', props=turn.details_props(), display='side'),
    }
    cl.user_session.get('turns')[turn.id] = entry
    answer = cl.Message(content='', elements=[entry['statut']])
    await answer.send()
    if not cl.user_session.get('closed'):
        await open_panel(entry)
    try:
        # aclosing : à l'arrêt, le flux est fermé dans cette tâche, et la requête HTTP coupée tout de suite
        async with aclosing(ask_agent(API_URL, history)) as events:
            async for kind, value in events:
                if kind == 'text':
                    first = turn.phase != 'writing'
                    turn.add_text(value)
                    await _show(answer, turn)
                    if first:
                        await refresh(entry)       # « Rédaction de la réponse »
                else:
                    turn.feed(value)
                    await _show(answer, turn)
                    await refresh(entry)
        turn.finish()
        history.append({'role': 'assistant', 'content': turn.text})
    except asyncio.CancelledError:
        # Le bouton Arrêter : la requête HTTP est coupée, et l'API arrête l'agent avec elle.
        turn.stop()
        history.pop()
        await _end(answer, entry)
        raise
    except AgentError as e:
        turn.fail(str(e))
        history.pop()
    await _end(answer, entry)


async def _end(answer: cl.Message, entry: dict) -> None:
    answer.content = entry['turn'].shown()
    await answer.update()
    await refresh(entry)
