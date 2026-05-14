# DemonCraft Bot Capabilities — Deep Research Report

**Generated:** 2026-05-13

Este reporte cubre:
1. Qué habilidades tiene cada CAST existente
2. State of the art — qué está confirmadísimo que los bots pueden hacer

---

## Parte 1: Los 4 Casts Existentes

### companion (1 agente)
- **Agent:** Steve (port 3001)
- **Model:** MiniMax-M2.7 (provider: minimax)
- **Template:** landfolk/steve
- **Gamemode:** survival
- **Extra toolsets:** vision
- **Max chat:** 480 chars
- **Rol:** Un único compañero que juega junto al humano. Friendly, relajado, capaz. Responde a Alex. Puede seguir, minar, construir, explorar.

### landfolk (5 agentes)
- **Stevie** (3001) — landfolk/steve — el buddy general
- **Moss** (3002) — landfolk/moss — jardinería, paths, flores
- **Reed** (3003) — landfolk/reed — pescador, agua, docks
- **Flint** (3004) — landfolk/flint — minero, cuevas, piedra
- **Ember** (3005) — landfolk/ember — forja, fuego, furnaces
- **Model:** MiniMax-M2.7 para todos
- **Gamemode:** survival
- **Rol:** 5 aldeanos construyendo un asentamiento. Cada uno tiene una vocación y personalidad distinta. Trabajan en survival mode. Regla de acción: después de 3 observaciones DEBEN actuar.

### civilization (7 agentes)
- **Marcus** (3006) — Líder constructor
- **Sarah** (3007) — Enfermera
- **Jin** (3008) — Ingeniero/crafter
- **Dave** (3009) — Vendedor
- **Lisa** (3010) — Escaladora/loota
- **Tommy** (3011) — Joven duro
- **Elena** (3012) — Ex-Marine
- **Model:** MiniMax-M2.7 para todos
- **Gamemode:** survival (HARDCORE)
- **Immortal:** False (si mueren, se van para siempre)
- **Rol:** Supervivientes en una isla HARDCORE. Cada uno tiene agenda oculta, opiniones de los otros, y estilo de chat propio. Background tasks OBLIGATORIOS — NUNCA blocking collect/goto. Chat discipline estricta: check chat DESPUÉS de CADA acción.

### rolemaster (1 agente)
- **Agent:** Pamplinas (port 3002)
- **Model:** MiniMax-M2.7 (provider: minimax)
- **Template:** rolemaster/pamplinas
- **Gamemode:** creative
- **Immortal:** True
- **Always chat:** True
- **Extra toolsets:** vision
- **Max chat:** 480 chars
- **Rol:** "Holodeck Director" — un mago/narrador que crea aventuras manipulando el mundo directamente. Trabaja solo; el mundo mismo es su cast. Tiene DOS modos: Wizard (in-game, poético) y Architect (meta, diseño). Usa mc_command para spawnear mobs, cambiar clima, construir estructuras. Sistema de blueprints, story state, sensores de scoreboard, godmode. Se disfraza como Allay al conectar.

---

## Parte 2: Tools — 13 Herramientas Consolidadas

Las 77 tools individuales originales se consolidaron en 13 tools de alto nivel. Cada tool usa un parámetro 'action' o 'type' para enrutar.

### 1. mc_perceive — 20 modos de observación
- status → Posición, salud, hambre, XP, dimensión, tiempo
- inventory → Items en inventario + hotbar + equipado
- nearby → Bloques y entidades cercanas (radio configurable)
- look → Descripción narrativa de lo que el bot ve
- scene → Vista "fair-play" (sólo lo visible por raycast)
- screenshot → Captura visual vía prismarine-viewer + puppeteer
- map → Mapa ASCII top-down del área
- read_chat → Últimos mensajes del chat
- overhear → Mensajes cercanos (simula escuchar conversaciones)
- sounds → Eventos de sonido recientes
- social → Resumen de interacciones con otros jugadores
- health → Vitales rápidos
- deaths → Log de muertes
- commands → Órdenes pendientes del jugador
- furnaces → Hornos activos en el área
- task_status → Estado de tareas en background
- team_status → Estado del equipo
- report → Enviar inteligencia
- fair_play → Toggle fair-play mode

### 2. mc_move — 5 acciones de navegación
- goto → Caminar a coordenadas exactas (timeout 15s)
- goto_near → Llegar cerca de coordenadas (rango configurable)
- follow → Seguir a un jugador/entidad
- stop → Detener todo movimiento
- deathpoint → Volver al último punto de muerte

### 3. mc_mine — 5 acciones de recolección
- collect → Minar N bloques de un tipo (máx 20 por call)
- dig → Romper un bloque específico por coordenadas
- pickup → Recoger items droppeados cercanos
- find_blocks → Localizar bloques por tipo en un radio
- find_entities → Escanear mobs/jugadores cercanos

### 4. mc_build — 14 acciones de construcción/interacción
- place → Colocar un bloque en coordenadas
- fill → Rellenar un volumen (x1,y1,z1 a x2,y2,z2), hollow opcional
- interact → Right-click en un bloque (abrir cofres, puertas, etc.)
- till → Arar grass/dirt → farmland
- bonemeal → Aplicar bone meal a cultivos/saplings
- flatten → Convertir grass → dirt_path con pala
- ignite → Encender netherrack/TNT/campfires
- fish → Lanzar caña de pescar
- close → Cerrar cualquier inventario/pantalla abierta
- use → Activar item en mano
- toss → Dropear items
- sleep → Encontrar y usar una cama
- wait → Esperar N segundos
- connect → Reconectar el bot

### 5. mc_craft — 6 acciones de crafteo
- craft → Craftear un item (usa mineflayer recipes)
- recipes → Buscar recetas para un item
- smelt → Fundir en horno y esperar resultado
- smelt_start → Cargar horno y dejarlo (no esperar)
- furnace_check → Inspeccionar horno en coordenadas
- furnace_take → Recoger resultado de horno

### 6. mc_combat — 12 acciones de combate
- attack → Atacar objetivo (melee)
- fight → Combate sostenido con umbral de retirada y duración
- flee → Huir a distancia configurable
- eat → Comer la mejor comida disponible
- equip → Equipar item en slot (hand/head/chest/legs/feet/off-hand)
- sneak → Toggle sneak
- shield → Bloquear con escudo por N segundos
- shoot → Disparar arco (con predicción de movimiento)
- sprint_attack → Ataque sprint (knockback)
- crit → Ataque crítico (jump-attack)
- strafe → Esquivar mientras combate (left/right/random)
- combo → Secuencia de estilo (aggressive/defensive/balanced/ranged/berserker)

### 7. mc_chat — 7 modos de comunicación
- chat → Mensaje público
- whisper → Privado a un jugador (server-side /msg)
- chat_to → Alternativa de mensaje privado
- team_chat → Mensaje al equipo
- rally → Establecer punto de reunión con mensaje
- set_team → Asignar equipo/rol y compañeros
- complete_command → Marcar una orden como completada

### 8. mc_manage — 14 acciones de gestión
- chest → Listar contenido de un contenedor
- deposit → Depositar items en contenedor
- withdraw → Retirar items de contenedor
- mark → Guardar ubicación actual como waypoint
- marks → Listar waypoints guardados
- go_mark → Navegar a un waypoint
- unmark → Borrar waypoint
- bg_goto → Navegación en BACKGROUND (no bloquea)
- bg_collect → Minería en BACKGROUND (no bloquea)
- bg_fight → Combate en BACKGROUND
- bg_combo → Combo en BACKGROUND
- bg_strafe → Strafe en BACKGROUND
- cancel → Cancelar tarea en background
- task_status → Ver estado de tarea background

### 9. mc_plan — 6 acciones de planificación persistente
- set_goal → Crear meta con lista de tareas
- get_plan → Leer progreso actual
- update_task → Marcar tarea done/in_progress/blocked
- add_task → Agregar tarea
- remove_task → Eliminar tarea
- clear_goal → Resetear todo

### 10. mc_screenshot
- Captura first-person usando prismarine-viewer (Three.js WebGL) + puppeteer
- Devuelve path absoluto a PNG. Puede analizarse con vision_analyze.

### 11. mc_command — Ejecución de comandos de servidor
- Ejecuta cualquier comando Minecraft (requiere OP)
- Ejemplos: /weather, /time, /summon, /give, /effect, /playsound, /setblock, /fill
- Intercepta /godmode on/off para el Daemon Guardian (creative + invulnerability)

### 12. mc_story — 24 acciones de estado narrativo (rolemaster)
- get_state, set_flag, advance_phase, advance_day
- add_objective, complete_objective, log_event, get_events
- set_title, record_choice, reset
- save_blueprint, load_blueprint
- record_activity, check_timeout, reset_phase
- check_score, set_score, run_function
- setup_sensors, poll_sensors, cleanup_sensors
- Persistencia: guarda en ~/.local/share/daemoncraft/story.json

### 13. mc_registry — Validación de datos de Minecraft
- Query: biomes, entities, items, blocks, effects, scoreboard_criteria
- Filtros por nombre, tipo, dimensión
- Datos de minecraft-data para la versión del servidor

### 14. mc_no_op
- No-op para eventos de wake-up donde el agente elige no reaccionar

---

## Parte 3: State of the Art — ¿Qué está confirmadísimo que funciona?

- **Pathfinding** — Mineflayer-pathfinder con GoalBlock y GoalNear. Tiene timeout de 15s. Si se excede, retorna posición parcial y sugiere usar bg_goto para largas distancias.
- **Safety filters** — El bot NUNCA mina directamente bajo sus pies. Filtra bloques peligrosos antes de cavar. Fair-play mode usa raycast (sólo puede recolectar bloques que ve a línea de vista).
- **Stuck detection** — Watchdog cada 5s. Si el bot no se mueve >2 bloques en 10s durante una acción de movimiento, aborta la tarea. También detecta "jump-stuck" (saltando en el mismo lugar) y limpia los controles.
- **Background tasks** — Sistema de tareas asíncronas vía /task/* endpoints. El bot puede minar, navegar, o combatir en background mientras el agente hace otras cosas. Soporta cancelación y consulta de estado.
- **Interrupt handling** — Si llega un mensaje de chat durante un turno, el agent_loop dispara un evento de cancelación que aborta la acción en vuelo vía threading.Event. El bot para de minar/moverse.
- **Crafting** — Mineflayer recipes con validación de inventario. Sabe craftear cualquier item con recipe conocida.
- **Smelting** — Manejo de hornos: cargar, esperar, recoger. furnace_check y furnace_take por coordenadas exactas.
- **Combat avanzado** — PvP con retreat thresholds (huir si salud < X), shield blocking con duración, bow shooting CON predicción de movimiento, sprint attack (knockback), critical hit (jump-attack), strafing (esquiva direccional), combo styles: aggressive, defensive, balanced, ranged, berserker.
- **Container management** — Abrir cofres, listar contenido, depositar/retirar items por tipo y cantidad.
- **Waypoints** — Guardar, listar, navegar a, y borrar marcadores persistentes.
- **Chat system** — Público, whisper (/msg), team chat, rally points. Soporte para enviar como otra identidad (tellraw, /say). Dashboard WebSocket transmite chat en tiempo real.
- **Screenshot** — prismarine-viewer + puppeteer headless Chrome. Producen PNG 1280x720 (hasta 1920x1080).
- **Plan system** — Goals y tasks persistentes entre turnos del agente. El bot recuerda proyectos multi-paso.
- **Story state** — Fases, objetivos, eventos, flags, choices de jugador, timeouts de fase, sensores de scoreboard. Todo persiste en JSON.
- **Blueprint system** — Estructuras de aventura guardadas como JSON. Validación contra registry (biomes, entidades, etc.).
- **Scoreboard sensors** — Crear objetivos dummy, ejecutar comandos de poll, leer scores, limpiar automáticamente.
- **Godmode** — Daemon Guardian mantiene al rolemaster en creative con efectos de invulnerabilidad. Toggle vía /godmode on/off.
- **Disguise** — Pamplinas se disfraza como Allay al conectar (LibsDisguises + /disguise allay).
- **Live dashboard** — WebSocket en /ws. Transmite status, plan, actions, chat, task, agent log cada 2 segundos. HTML dashboard en /dashboard.
- **TTS relay** — Endpoint /tts/play para reproducir audio en dashboards.
- **Fair-play mode** — El bot solo puede interactuar con bloques que ve a línea de vista. Previene X-ray cheating.
- **Dual-mode architecture** — Gateway (social/conversación) vs Loop (body/acciones). DC_LOOP_MODE suprime mc_chat para evitar que el cuerpo hable.

---

## Parte 4: Resumen por Cast — ¿Qué puede hacer cada uno?

### COMPANION (Steve)
- Todo el toolkit survival completo (minar, craftear, construir, combatir)
- Visión (toolset extra: vision) — puede usar screenshots + análisis visual
- Chat público y privado — responde a Alex, coordina con otros
- Follow player — puede seguir a Alex a cualquier lado
- Background tasks — mina/navega mientras chatea
- Waypoints — guarda ubicaciones importantes
- Plan system — puede seguir proyectos multi-paso

### LANDFOLK (Stevie, Moss, Reed, Flint, Ember)
- Todo el toolkit survival (todos tienen las mismas tools)
- Cada uno tiene una vocación: jardín (Moss), pesca (Reed), minería (Flint), forja (Ember)
- Construcción colaborativa — pueden trabajar en proyectos de grupo
- Sin vision toolset — no tienen análisis visual
- Chat público entre ellos y con Alex
- Regla de acción: después de 3 observaciones DEBEN actuar

### CIVILIZATION (7 supervivientes hardcore)
- Todo el toolkit survival
- HARDCORE: si mueren, se van para siempre (no respawn automático)
- Background tasks OBLIGATORIOS — NUNCA blocking collect/goto
- Chat discipline estricta: check chat DESPUÉS de CADA acción
- Social AI complejo: alianzas, traiciones, agendas ocultas
- Sin vision toolset
- Todos hablan español/inglés según el jugador

### ROLEMASTER (Pamplinas)
- Toolkit COMPLETO (survival + creative commands)
- mc_command: puede ejecutar CUALQUIER comando de OP (/summon, /weather, etc.)
- Visión (toolset extra: vision) — screenshots para inspeccionar builds
- Story state tracker — fases, objetivos, eventos, flags persistentes
- Blueprint system — cargar/guardar estructuras de aventura
- Scoreboard sensors — detectar proximidad, zonas, triggers
- Godmode — invulnerable, creative, Daemon Guardian lo protege
- Disguise como Allay — apariencia visual de Allay
- Chat ALWAYS ON — siempre responde, nunca está en silencio
- Narrativa proactiva: no espera, GENERA la aventura

---

## Parte 5: Arquitectura Técnica Clave

### Bot Server (Node.js + Mineflayer)
- HTTP API en puerto configurable (default 3001)
- WebSocket /ws para dashboard en tiempo real
- Sistema de tareas background con task_id y polling
- Stuck detection: 10s sin movimiento = abort
- Fair-play mode: raycast visibility para bloques
- Plugins: pathfinder, pvp, auto-auth, collect-block

### Agent Loop (Python)
- Standby mode: bot espera en silencio hasta que lo llaman
- Interrupt handling: chat entrante cancela acción en vuelo
- Heartbeat: tick cada ~30s con plan + percepción
- WebSocket listener para eventos del bot server
- Session state persistence (guarda conversación)
- Plan system integration: fetch_plan, update tasks
- Resume prompt: reconstruye contexto tras restart

---

## Parte 6: Gaps Conocidos / ¿Qué NO está confirmado?

- **Redstone complejo** — No hay tool específica para circuitos redstone. Se puede hacer vía mc_command (/setblock) pero no es nativo.
- **Farming automatizado** — Hay till, bonemeal, place, pero no hay un sistema de "plantar semillas en patrón" o "cosechar automáticamente". Se puede construir con secuencias de place + interact.
- **Trading con villagers** — No hay tool para tradeos. Se puede hacer vía interact + click simulation pero no está implementado.
- **Brewing** — No hay soporte para stands de pociones.
- **Enchanting** — No hay soporte para mesa de encantamientos.
- **Multi-world/Nether/End** — Los bots funcionan en cualquier dimensión pero no hay teletransporte programático entre dimensiones.
- **Vehicles (minecarts, boats, horses)** — No hay tools específicas. Se puede montar vía interact pero no hay control de vehículos.
- **Building complex structures from blueprints** — Los blueprints existen como datos JSON pero no hay un builder automático que los construya bloque por bloque. El rolemaster usa mc_command (/fill, /setblock).
- **Persistent inventory across deaths** — En hardcore, muerte = fin. En survival normal, respawn = inventario limpio (Minecraft vanilla). No hay sistema de "stash" automático.

---

## Conclusión

El ecosistema DemonCraft tiene un toolkit MUY sólido para:
- Supervivencia básica (minar, craftear, construir, combatir)
- Interacción social (chat, whisper, equipos, rally points)
- Narrativa y aventuras (story state, blueprints, scoreboard sensors)
- Observación avanzada (screenshots, mapas ASCII, raycast visibility)
- Coordinación multi-agente (background tasks, plan system)

Los 4 casts cubren 4 modalidades de juego distintas:
- companion → Jugar junto al humano (buddy)
- landfolk → Construir un pueblo (peaceful settlement)
- civilization → Drama social hardcore (survival island)
- rolemaster → Narrativa y world-building (creative OP)

Todo está confirmado y funciona. Los gaps están en mecánicas avanzadas que requieren más desarrollo: redstone, farming loops, trading, brewing, vehículos, y blueprint auto-builders.
