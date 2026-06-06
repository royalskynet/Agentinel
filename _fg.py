import mini, webview, time
print("creating MiniApi...", flush=True)
api=mini.MiniApi()
print("MiniApi ready, creating window url=", mini.MINI_UI, flush=True)
print("file exists:", __import__('os').path.exists(mini.MINI_UI), flush=True)
w=webview.create_window("t", url=mini.MINI_UI, js_api=api, frameless=True, on_top=True, hidden=False, width=372, height=524)
api.window=w
def f():
    time.sleep(7)
    try: w.destroy()
    except Exception as e: print("destroy err", e, flush=True)
webview.start(f, debug=False)
print("webview.start returned", flush=True)
