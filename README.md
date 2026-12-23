<div align="center">

# PitchWeave

**Un changeur de voix en temps réel pour Windows : votre micro, converti par un modèle RVC, vers la sortie audio de votre choix.**

[Écouter](#écouter) · [Installation](#installation) · [Utilisation](#utilisation) · [Fonctionnement](#fonctionnement) · [Dépannage](#dépannage)

</div>

PitchWeave est une petite interface [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) posée sur le moteur de [Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) (RVC). La conversion est un portage de la boucle temps réel de `realtime_gui.py`. La fenêtre de l'application s'intitule « Voice Changer RVC ».

## Écouter

| Extrait | Fichier |
|---|---|
| Voix d'entrée (grave) | [1_entree_voix_grave.wav](extraits/1_entree_voix_grave.wav) |
| Voix convertie, 150 ms | [2_converti_150ms.wav](extraits/2_converti_150ms.wav) |
| Voix convertie, 500 ms | [3_converti_500ms.wav](extraits/3_converti_500ms.wav) |

Les durées indiquées viennent des noms de fichiers. L'application traite des blocs de 150 ms.

## Fonctionnalités

- Conversion du micro en direct avec un modèle `.pth` et, en option, un fichier `.index`
- Réglage du pitch de -12 à +12 demi-tons
- Réglage de l'index rate de 0 à 1 (sans effet si aucun index n'est chargé)
- Noise gate réglable de -60 à 0 dB (-60 dB le désactive)
- Mode sans modèle : la voix passe telle quelle, pratique pour tester le routage
- Affichage de la latence estimée et du temps de calcul, avec une alerte « trop lent »
- Présélection d'une entrée dont le nom contient « Micro » et d'une sortie `CABLE Input` ou `Voicemeeter Input`

## Prérequis

- **Windows** : seuls les périphériques audio WASAPI sont listés.
- **RVC installé** dans `C:\RVC`, ou dans le dossier désigné par la variable d'environnement `RVC_DIR`, avec son environnement virtuel dans `.venv`.
- Les fichiers `assets/hubert_base/` et `assets/rmvpe/rmvpe.pt` de RVC.
- Un modèle vocal `.pth`, non fourni par ce dépôt.
- Facultatif : un câble audio virtuel (VB-CABLE, Voicemeeter) pour envoyer la voix convertie vers une autre application.

## Installation

PitchWeave n'installe pas RVC. Le script `lancer.cmd` mentionne un `rvc-voice-changer.cmd` qui **n'est pas inclus dans ce dépôt** : installez RVC à la main.

**1. Installer RVC** en suivant son [README officiel](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI#readme) (Python 3.12 x64, PyTorch adapté à votre matériel, puis téléchargement de `hubert_base` et `rmvpe.pt`), dans `C:\RVC`.

**2. Récupérer PitchWeave :**

```powershell
git clone https://github.com/tthuna/PitchWeave.git
```

**3. Lancer l'application :**

```powershell
.\PitchWeave\lancer.cmd
```

`lancer.cmd` utilise le Python de `.venv` dans le dossier RVC et y installe `customtkinter` (version 5.x) s'il manque.

Si RVC se trouve ailleurs, définissez `RVC_DIR` avant de lancer :

```powershell
$env:RVC_DIR = "D:\RVC"
```

## Utilisation

1. Choisissez le **Microphone** et la **Sortie**. Le bouton **Actualiser les périphériques** relit la liste.
2. Choisissez un **Modèle .pth** et, si vous en avez un, son **Index**. Les boîtes de dialogue s'ouvrent dans `assets/weights` et `assets/indices` du dossier RVC.
3. Cliquez sur **Démarrer**. Le premier chargement du modèle prend plusieurs secondes.
4. Ajustez **Pitch**, **Index rate** et **Seuil de bruit** pendant que la voix passe.

Pour changer de périphérique ou de modèle, cliquez d'abord sur **Arrêter**.

Pour parler avec la voix convertie dans une autre application, choisissez `CABLE Input` (ou `Voicemeeter Input`) comme sortie, puis la sortie correspondante du câble virtuel comme micro dans cette application.

## Fonctionnement

```mermaid
flowchart LR
    A[Micro WASAPI] --> B[Mixage mono]
    B --> C[Noise gate]
    C --> D{Modèle chargé ?}
    D -- oui --> E[RVC + RMVPE]
    E --> F[Volume et raccord SOLA]
    F --> G[Sortie WASAPI]
    D -- non --> G
```

| Fichier | Rôle |
|---|---|
| [`app.py`](app.py) | Interface graphique ; charge le modèle hors du fil de l'interface |
| [`audio.py`](audio.py) | Liste des périphériques, noise gate et flux audio (`sounddevice`) |
| [`engine.py`](engine.py) | Conversion : rééchantillonnage, inférence RVC, suivi du volume, raccord SOLA |
| [`lancer.cmd`](lancer.cmd) | Lanceur Windows |
| [`test_audio.py`](test_audio.py) | Autotest du routage, sans matériel audio |

Paramètres fixés dans le code :

| Paramètre | Valeur | Fichier |
|---|---|---|
| `BLOCK_TIME` | 0,15 s | `audio.py` |
| `CROSSFADE_TIME` | 0,05 s | `engine.py` |
| `EXTRA_TIME` | 2,5 s | `engine.py` |

Réduire `BLOCK_TIME` diminue la latence, à condition que le calcul d'un bloc reste plus court que le bloc lui-même. La latence affichée est une estimation : tampon de sortie, plus un bloc, plus le temps de calcul.

## Développement

L'autotest vérifie le noise gate et le routage sans modèle. Depuis le dossier `PitchWeave`, avec `RVC_DIR` à sa valeur par défaut :

```powershell
C:\RVC\.venv\Scripts\python.exe test_audio.py
```

Il affiche `OK` en cas de succès. Il ne teste ni l'interface ni la conversion RVC.

## Dépannage

| Symptôme | Piste |
|---|---|
| « RVC n'est pas installé dans… » | Vérifiez que `.venv\Scripts\python.exe` existe dans le dossier RVC, ou définissez `RVC_DIR`. |
| « Impossible de démarrer » | Le périphérique est peut-être occupé (Voicemeeter, par exemple) : essayez-en un autre. |
| « modèle ou index illisible » | Le détail de l'erreur s'affiche dans la console. |
| Latence marquée « (trop lent) » | Le calcul dépasse la durée d'un bloc : augmentez `BLOCK_TIME` ou utilisez un GPU plus rapide. |

## Usage responsable

N'imitez pas la voix d'une personne sans son accord, et ne faites pas passer une voix convertie pour la sienne.
