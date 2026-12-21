// Player-facing controls, ordered top to bottom in two columns of eight.
// D3DApp::MsgProc handles discrete actions. Movement uses physical key
// positions, so both standard French and US layouts are shown.
#pragma once
#include <cstddef>

namespace GameControls {
    struct Binding { const wchar_t* key; const wchar_t* action; };
    struct Page { const wchar_t* title; const Binding* bindings; int count; };

    static const Binding walking[] = {
        {L"↑ / ↓", L"Avancer ou reculer"},
        {L"← / →", L"Faire un pas de côté"},
        {L"ZQSD / WASD", L"Se déplacer au clavier"},
        {L"Souris", L"Regarder autour de soi"},
        {L"Maj", L"Courir"},
        {L"Ctrl", L"S’accroupir"},
        {L"Espace", L"Sauter"},
        {L"0", L"Mettre ou retirer le casque"},

        {L"E", L"Ouvrir ou fermer une porte"},
        {L"E", L"S’asseoir ou se lever"},
        {L"H", L"Balancement de la marche"},
        {L"K", L"Ouvrir ou fermer le dôme"},
        {L"X, 2, molette", L"Sortir ou ranger le pistolet"},
        {L"Clic droit", L"Maintenir pour viser"},
        {L"Clic gauche", L"Tirer"},
        {L"R", L"Recharger"},
    };

    static const Binding shuttle[] = {
        {L"E", L"Prendre le siège pilote"},
        {L"7", L"Appeler les passagers"},
        {L"5", L"Replier la passerelle"},
        {L"8", L"Préparer la cabine"},
        {L"9", L"Démarrer les moteurs"},
        {L"Entrée", L"Demander le feu vert"},
        {L"L", L"Décoller"},
        {L"L", L"Atterrir ou annuler l’approche"},

        {L"2", L"Déployer ou replier les ailes"},
        {L"3", L"Sortir ou rentrer le train"},
        {L"4", L"Ouvrir ou fermer l’aérofrein"},
        {L"5", L"Déployer la passerelle au sol"},
        {L"6", L"Rétablir les automatismes"},
        {L"E", L"Se lever au sol ou en vol auto"},
        {L"K", L"Ouvrir ou fermer le dôme"},
        {L"P", L"Commandes de la navette"},
    };

    static const Binding flight[] = {
        {L"Souris", L"Piloter en vol manuel"},
        {L"Molette", L"Régler les gaz"},
        {L"↑", L"Passer à plein gaz"},
        {L"Maj", L"Activer la surpuissance"},
        {L"↓ ou X", L"Freiner"},
        {L"Espace / Ctrl", L"Sur jets · monter, descendre"},
        {L"Espace / Ctrl", L"Sur les ailes · cabrer, piquer"},
        {L"ZS ou WS", L"Mêmes commandes verticales"},

        {L"Q / D", L"Virer ou glisser (AZERTY)"},
        {L"A / D", L"Virer ou glisser (QWERTY)"},
        {L"A / E", L"Roulis en manuel (AZERTY)"},
        {L"Q / E", L"Roulis en manuel (QWERTY)"},
        {L"Clic droit", L"Maintenir pour regarder"},
        {L"H", L"Basculer en regard libre"},
        {L"R", L"Recentrer la vue"},
        {L"Suppr", L"Reprendre le pilotage"},
    };

    static const Binding rover[] = {
        {L"E", L"Monter par la porte gauche"},
        {L"↑", L"Accélérer"},
        {L"↓", L"Passer en marche arrière"},
        {L"← / →", L"Braquer à gauche ou à droite"},
        {L"ZQSD / WASD", L"Conduire au clavier"},
        {L"Espace", L"Freiner"},
        {L"E", L"Descendre à l’arrêt"},
        {L"E", L"Inverser le mouvement en cours"},

        {L"Souris", L"Regarder autour de soi"},
        {L"Tab", L"Vue intérieure ou extérieure"},
        {L"R", L"Recentrer la vue"},
        {L"Fin", L"Maintenir pour parler à l’IA"},
        {L"Inser", L"Consulter l’ordinateur"},
        {L"Suppr", L"Reprendre la conduite"},
    };

    static const Binding companion[] = {
        {L"Fin", L"Maintenir pour parler à l’IA"},
        {L"Relâcher Fin", L"Transmettre la demande"},
        {L"Inser", L"Ouvrir ou fermer le dialogue"},
        {L"Entrée", L"Envoyer le message écrit"},
        {L"Ctrl + V", L"Coller du texte"},
        {L"Retour arrière", L"Effacer le dernier caractère"},
        {L"Ctrl + K", L"Configurer les services IA"},
        {L"Échap", L"Fermer le dialogue"},

        {L"1 / 2 / 3", L"Choisir une option proposée"},
        {L"Clic gauche", L"Choisir une action à l’écran"},
        {L"Suppr", L"Interrompre le guidage"},
        {L"Entrée", L"Appeler la radio hors dialogue"},
        {L"Y", L"Couper ou rétablir le son"},
    };

    static const Binding display[] = {
        {L"Échap", L"Ouvrir le menu ou reprendre"},
        {L"Alt + Entrée", L"Basculer en plein écran"},
        {L"Maj + I", L"Afficher ou masquer les FPS"},
        {L"Alt maintenu", L"Libérer le curseur"},
        {L"M", L"Libérer ou capturer la souris"},
        {L"Tab", L"Changer de vue en véhicule"},
        {L"U", L"Affichage sur la verrière"},
        {L"Y", L"Couper ou rétablir le son"},

        {L"Retour arrière", L"Détacher ou ramener la caméra"},
        {L"Début", L"Changer de mode de caméra"},
        {L"Clic droit", L"Orienter la caméra libre"},
        {L"Molette", L"Régler la vitesse de caméra"},
        {L"Flèches", L"Déplacer la caméra"},
        {L"Page ↑ / ↓", L"Monter ou descendre"},
        {L"Maj + ← / →", L"Roulis en caméra libre"},
    };

    template<std::size_t N>
    constexpr Page MakePage(const wchar_t* title, const Binding (&bindings)[N]) {
        static_assert(N <= 16, "Two columns of eight controls per page");
        return {title, bindings, static_cast<int>(N)};
    }

    static const Page pages[] = {
        MakePage(L"À pied", walking),
        MakePage(L"Navette V9", shuttle),
        MakePage(L"Pilotage", flight),
        MakePage(L"Rover", rover),
        MakePage(L"IA et radio", companion),
        MakePage(L"Vues et écran", display),
    };
    static constexpr int pageCount = static_cast<int>(sizeof(pages) / sizeof(pages[0]));
}
