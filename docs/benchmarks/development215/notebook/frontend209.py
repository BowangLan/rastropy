"""Genuine terminal frontend with declared rich MIME configuration; no stubs."""


def create_shell():
    from IPython.core.formatters import DisplayFormatter
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.terminal.interactiveshell import TerminalInteractiveShell
    from traitlets.config import Config

    assert not InteractiveShell.initialized() and not TerminalInteractiveShell.initialized()
    config = Config()
    config.TerminalInteractiveShell.simple_prompt = True
    # Terminal's default is plain text. Use genuine DisplayFormatter's complete
    # default MIME set explicitly so the public capture utility retains inline
    # PNG/HTML rather than silently losing plots. No formatter is stubbed.
    config.DisplayFormatter.active_types = DisplayFormatter().format_types
    shell = TerminalInteractiveShell.instance(config=config)
    assert type(shell) is TerminalInteractiveShell
    assert shell.simple_prompt is True
    assert "image/png" in shell.display_formatter.active_types
    assert "text/html" in shell.display_formatter.active_types
    return shell
