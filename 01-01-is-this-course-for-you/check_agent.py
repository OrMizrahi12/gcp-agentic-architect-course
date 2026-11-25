TOOLS = {}

def tool(func):
    TOOLS[func.__name__] = func
    return func

@tool
def track_parcel(parcel_id: str) -> dict:
    return {"parcel": parcel_id, "status": "out for delivery"}

class Agent:
    def __init__(self, name, tools):
        self.name = name
        self.tools = tools

dispatch = Agent("dispatch", list(TOOLS))
print(dispatch.name, "can call", dispatch.tools)
print(track_parcel("KC-1042"))
