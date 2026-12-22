"""更新 VCStage (docs/adr/0011). Run it from a fresh clone of vcstage-template, not from the project:

    python <clone>/shell/update_vcstage check <project>

It uses only the standard library and git. It imports nothing else from shell/, because shell/ can be broken.
"""
