"""List of extra dashboard sections, in the order they appear.
Each entry is a module name in this folder. Each module must define:
  TITLE  = "Heading text"
  ANCHOR = "short-id"   (letters, digits, hyphens)
  def render(): returns a string of safe HTML (the body, without the heading)
"""
SECTIONS = ["alerts", "bosschat", "command", "plainchat", "live", "asklocal", "system", "models", "roster", "costs", "trends", "activity", "logs", "files"]
