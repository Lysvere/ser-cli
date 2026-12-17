local mp = require 'mp'
local last, duration = 0, 0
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

mp.observe_property('duration', 'number', function(_, t)
    if t and t > 0 and t < math.huge then duration = t end
end)
mp.observe_property('time-pos', 'number', function(_, t)
    if t then last = math.max(0, t) end
end)
mp.register_event('end-file', function(event)
    local f = assert(io.open(os.getenv('SER_RESULT'), 'w'))
    f:write(math.floor(last * 1000), ' ', event.reason or 'error', ' ', math.floor(duration * 1000))
    f:close()
end)
