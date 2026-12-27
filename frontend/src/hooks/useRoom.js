import { useCallback, useEffect, useRef, useState } from 'react'
import { io } from 'socket.io-client'
import { API_BASE, SIGNED_OUT_EVENT, clearRoom, loadRoom, saveRoom } from '../lib/api'

/**
 * The live connection and the table we're at. `setScreen` is called when the
 * server moves us: onto a table, or back to the menu when the table is gone.
 */
export function useRoom({ token, username, setBalance, syncBalance, setScreen }) {
  const [connected, setConnected] = useState(false)
  const [roomCode, setRoomCode] = useState('')
  const [tableState, setTableState] = useState(null)
  const [soloMode, setSoloMode] = useState(false)
  const [createdRoom, setCreatedRoom] = useState(null) // { code } while the share step is showing
  const socketRef = useRef(null)
  const shareAfterCreate = useRef(false)
  const deepLinkRoom = useRef(null)

  // One connection per sign-in: the server ties it to the account in the token.
  useEffect(() => {
    if (!token) return
    const socket = io(API_BASE, { transports: ['websocket'], auth: { token } })
    socketRef.current = socket
    const enter = (data) => {
      saveRoom(data.room)
      setRoomCode(data.room); setTableState(data.state); syncBalance(data.state)
    }
    socket.on('connect', () => {
      // After a reload or a dropped connection, go back to our table.
      if (!deepLinkRoom.current && loadRoom()) {
        socket.emit('join_room', { room: loadRoom(), rejoin: true })
      }
      setConnected(true)
    })
    socket.on('connect_error', (err) => {
      if (err.message === 'auth') window.dispatchEvent(new Event(SIGNED_OUT_EVENT))
    })
    socket.on('disconnect', () => setConnected(false))
    socket.on('profile', (data) => setBalance(data.username, data.balance))
    socket.on('room_gone', () => {
      clearRoom(); setTableState(null)
      setScreen(s => (s === 'TABLE' ? 'MENU' : s))
    })
    socket.on('room_created', (data) => {
      enter(data)
      if (shareAfterCreate.current) {
        shareAfterCreate.current = false
        setCreatedRoom({ code: data.room }) // show the share step first
      } else {
        setScreen('TABLE')
      }
    })
    socket.on('room_joined', (data) => {
      setSoloMode(!!data.state.isSolo)
      enter(data)
      setScreen(s => (s === 'CREATE' ? s : 'TABLE')) // a reconnect must not skip the share step
    })
    socket.on('state_update', (data) => { setTableState(data); syncBalance(data) })
    socket.on('error', (data) => alert(data.message))
    return () => { socket.disconnect(); setConnected(false) }
  }, [token, syncBalance, setBalance, setScreen])

  // Follow a share link once we're connected and signed in.
  useEffect(() => {
    if (connected && username && deepLinkRoom.current) {
      const code = deepLinkRoom.current
      deepLinkRoom.current = null
      socketRef.current.emit('join_room', { room: code })
    }
  }, [connected, username])

  const joinWhenReady = useCallback((code) => { deepLinkRoom.current = code }, [])

  const createSolo = (settings) => {
    setSoloMode(true)
    shareAfterCreate.current = false
    socketRef.current.emit('create_room', { settings, is_public: false, solo: true })
  }

  const createShared = ({ settings, isPublic, name, bots }) => {
    setSoloMode(false)
    shareAfterCreate.current = true
    socketRef.current.emit('create_room', { settings, is_public: isPublic, room_name: name, bots })
  }

  const join = (code) => {
    setSoloMode(false)
    socketRef.current.emit('join_room', { room: code })
  }

  /** Send an event about the current table. */
  const send = (event, data = {}) => socketRef.current.emit(event, { room: roomCode, ...data })

  /** Forget the table without telling the server (signing out does that). */
  const forget = useCallback(() => { clearRoom(); setTableState(null) }, [])

  const leave = () => { send('leave_room'); forget() }

  return {
    connected, roomCode, tableState, soloMode, createdRoom,
    clearCreatedRoom: () => setCreatedRoom(null),
    joinWhenReady, createSolo, createShared, join, send, leave, forget,
  }
}
