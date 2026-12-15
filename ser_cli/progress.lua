local mp = require 'mp'
local last = 0
local function signal(name)
    io.stdout:write(name, '\n')
    io.stdout:flush()
end
local function window(_, ready)
    if ready then
        mp.unobserve_property(window)
        signal('SER_WINDOW')
    end
end
mp.observe_property('vo-configured', 'bool', window)
local function frame()
    if mp.get_property_native('video-params') then
        mp.unregister_event(frame)
        signal('SER_FRAME')
    end
end
mp.register_event('playback-restart', frame)

mp.observe_property('time-pos', 'number', function(_, t)
    if t then last = math.max(0, math.floor(t)) end
end)
mp.register_event('end-file', function(event)
    local f = assert(io.open(os.getenv('SER_RESULT'), 'w'))
    f:write(last, ' ', event.reason or 'error')
    f:close()
end)
