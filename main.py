import asyncio
import os
import sys
from src.ui.app import VintedApp

if __name__ == "__main__":
    if bool(getattr(sys, "frozen", False)):
        os.environ.setdefault("VINTED_PORTABLE", "1")

    if "--self-test" in sys.argv:
        async def run():
            from playwright.async_api import async_playwright

            pw = await async_playwright().start()
            await pw.stop()

        try:
            asyncio.run(run())
            print("SELF_TEST_OK")
            raise SystemExit(0)
        except SystemExit:
            raise
        except Exception as e:
            print(f"SELF_TEST_FAIL: {e}")
            raise SystemExit(1)

    app = VintedApp()
    app.mainloop()
