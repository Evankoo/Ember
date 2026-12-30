# Ember Workbench Design

Inherits Ember's warm paper reading surface, dark sidebar and light serif headings; uses the shared styles and never creates a separate visual system per page.

- Base colors: paper #f7f6f2, surface #fdfcf9, body text #24231f, secondary text #767169, dividers #dedad1, sidebar #111827, AI action #7a242a.
- Permanent entries: Home, Projects, Review, Library, Settings. The workspace lists only registered projects; there is no archive center entry or page.
- Home states the current intent and searches existing work; Projects shows current focus, active tasks and those completed in the last 30 days; a project's details show the description and timeline alongside its tasks, deliverables and inputs.
- Review reads records, selects a scope and forms suggestions and reports; the Library is organized by file.
- Task details read the goal, description, result, optional next steps and log in that order; material references keep their real source.
- Settings holds only the service status and the basic Skills of the current document library; no AI tool is registered there. Its buttons share a light paper background and a thin border, and keep hover, keyboard focus and disabled states.
- AI buttons only copy a prompt, which the user pastes into whichever AI tool they like; “Look first” lets them read it and change the task before copying. No software is opened, no model is called and no task status changes.
- Wide screens read side by side, medium screens move content to full rows, and phones use a reading drawer and a closable navigation; visible controls never overflow horizontally. Dialogs support Tab, Escape and returning focus.

Interaction is trimmed to the public edition's capabilities; data, authorization and lifecycle belong to AGENTS.md and the storage methods.
