# window-inertia

sooooo funnyyyyy

Lâche une fenêtre en plein mouvement et elle continue de glisser, ralentit petit à petit et rebondit sur les bords de l'écran.

Ça marche sous Linux en session **X11** (GNOME, et en principe n'importe quel gestionnaire de fenêtres compatible EWMH). Pas besoin de sudo ni de dépendance : c'est du Python 3 qui parle directement à `libX11` via `ctypes`.

## Installation

```bash
git clone https://github.com/HorusExE69/window-inertia.git
cd window-inertia
./install.sh
```

Le script copie les fichiers dans `~/.local/share/window-inertia/`, ajoute la commande `window-inertia` dans `~/.local/bin/` et lance l'inertie.

### Depuis le sgoinfre (42 Lyon)

```bash
mkdir -p ~/.local/share/window-inertia ~/.local/bin && cp /sgoinfre/habretagmaisenmieux/window-inertia/* ~/.local/share/window-inertia/ && ln -sf ~/.local/share/window-inertia/window-inertia ~/.local/bin/window-inertia && ~/.local/bin/window-inertia on
```

## Utilisation

```bash
window-inertia          # bascule on/off
window-inertia on
window-inertia off
window-inertia status
```

Avec `on`, l'inertie se relance aussi à chaque ouverture de session (un fichier est ajouté dans `~/.config/autostart/`). `off` arrête le démon et retire ce fichier.

Si `window-inertia` n'est pas trouvée, c'est que `~/.local/bin` n'est pas dans ton `PATH` : lance `~/.local/bin/window-inertia` à la place.

## Comportement

- La vitesse est mesurée sur les 80 dernières ms du drag. Si tu t'arrêtes avant de lâcher, la fenêtre ne glisse pas.
- Un clic pendant qu'une fenêtre glisse l'arrête net.
- Une fenêtre qui se met en tiling, se maximise ou passe en plein écran au lâcher ne glisse pas.

## Réglages

Les constantes sont en haut de `window_inertia.py` :

| Constante    | Défaut | Effet                                                    |
|--------------|--------|----------------------------------------------------------|
| `FRICTION`   | `4.0`  | Plus haut, la fenêtre s'arrête plus vite                 |
| `BOUNCE`     | `0.45` | Vitesse gardée au rebond sur un bord (`0` = arrêt net)   |
| `MIN_SPEED`  | `300`  | Vitesse minimale (px/s) pour déclencher le glissement    |
| `MAX_SPEED`  | `6000` | Vitesse maximale (px/s)                                  |
| `STOP_SPEED` | `25`   | En dessous de cette vitesse (px/s), la fenêtre s'arrête  |

Après une modification : `window-inertia off && window-inertia on`.

## Comment ça marche

Le démon interroge le pointeur 120 fois par seconde. Tant que le clic gauche est enfoncé, il note la position de la fenêtre active. Au lâcher, s'il voit qu'elle bougeait encore vite, il la déplace image par image avec des messages `_NET_MOVERESIZE_WINDOW`, en freinant sa vitesse de façon exponentielle et en la gardant dans la zone de travail de l'écran.

Il n'utilise pas d'extension GNOME : sur les postes de 42, la liste des extensions activées est verrouillée.
