# This file owns the dialogue, decisions, checkpoints and order of events.
story releve
version 1
title La relève
route retour_lune
start matin
migrate fin_souvenir fin

scene matin
notice La relève · Un vol pour la Lune
say Bonjour ! Ça fait plaisir de te retrouver. Huit personnes attendent à l’aire 43 pour prendre la relève sur la première lune. Ça te dit de les emmener ?
goal Transport facultatif en V9, de l’aire 43 à l’aire 1 de la première lune. Tu peux aussi partir te promener.
choice accept quai J’accepte
choice defer plus_tard Plus tard
choice decline libre Je refuse

scene plus_tard
notice La relève · En attente
say Bien sûr, on a le temps. Tu me dis quand tu veux en reparler.
goal Offre en attente. L’équipe doit rejoindre la première lune depuis l’aire 43.
choice accept quai J’accepte
choice decline libre Je refuse

scene libre
notice Journée libre
say D’accord. Alors, la matinée est à toi !
goal Tu as décliné le transport. Le reste de la journée t’appartient.
end

scene quai
notice Rejoins la V9 · Aire 43
say Ça marche ! L’équipe t’attend à l’aire 43. Rejoins la V9 et installe-toi aux commandes.
goal L’équipe attend au pied de la passerelle. Monte à bord, ouvre la porte et installe-toi aux commandes avec E.
on transport_ready embarquement

scene embarquement
resume quai
notice Appelle l’équipe à bord
say Tout le monde est là. Tu peux lancer l’embarquement, ou me confier le vol jusqu’à l’aire 1.
goal Appelle les passagers avec 7 ou demande au copilote de les faire monter. À quai, Tab montre la passerelle. Avec E, tu peux te lever et regarder l’équipe s’installer. Tu peux aussi confier le vol au copilote.
on departed montee

scene montee
resume quai
notice En route · Première lune
say Tout le monde est à bord. Cap sur la première lune, aire 1.
goal Pilote la V9 ou confie le vol au guidage. La destination est l’aire 1 de la première lune.
on beyond_atmosphere passage
on landed arrivee
on delivered fin

scene passage
resume quai
notice À gauche · Navette de la deuxième lune
say Tiens, regarde à gauche. C’est la navette de la deuxième lune qui nous rattrape !
goal La V9 de la deuxième lune nous double par la gauche. En pilotage manuel, maintiens le bouton droit et tourne la tête avec la souris. Le vol continue.
on salute_seen salut
on routes_split traversee
on landed arrivee
on delivered fin

scene salut
resume quai
notice La relève · Salut en vol
say Tu as vu ce petit battement d’ailes ? C’est leur façon de nous dire bon voyage.
goal La navette de la deuxième lune nous a salués. Tu peux la suivre du regard pendant qu’elle s’éloigne.
on routes_split traversee
on landed arrivee
on delivered fin

scene traversee
resume quai
notice Première lune · Aire 1
say C’est ici que nos routes se séparent. Nous, on garde le cap sur la première lune.
goal Pose la V9 sur l’aire 1 de la première lune.
on landed arrivee
on delivered fin

scene arrivee
resume quai
notice Au sol · Ouvre la passerelle
say On est posés sur l’aire 1. Tu peux déployer la passerelle.
goal Déploie la passerelle avec 5 une fois la V9 posée sur l’aire 1.
on departed traversee
on delivered fin

scene fin
notice La relève · Vol accompli
say La passerelle est en place. La relève est arrivée. Merci pour le vol !
goal Les huit membres de la relève sont arrivés sur la première lune.
end
