import React, { useState, useEffect } from 'react';
import { View, Text, StyleSheet, TextInput, TouchableOpacity, ScrollView, Switch, Image } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

const API_URL = (process.env.EXPO_PUBLIC_API_URL || 'http://localhost:8010').replace(/\/$/, ''); // En móvil físico define EXPO_PUBLIC_API_URL=http://<IP_LAN>:8010 en mobile_app/.env

export default function App() {
  const [token, setToken] = useState<string | null>(null);
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('admin123');
  
  const [sensorData, setSensorData] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [timestamp, setTimestamp] = useState(Date.now());

  const alarmaActiva = sensorData?.sensores?.alarma_activa || false;

  useEffect(() => {
    let t: any;
    if (alarmaActiva) {
      t = setInterval(() => setTimestamp(Date.now()), 1000);
    }
    return () => clearInterval(t);
  }, [alarmaActiva]);

  const handleLogin = async () => {
    try {
      const formData = new URLSearchParams();
      formData.append('username', username);
      formData.append('password', password);

      const res = await fetch(`${API_URL}/token`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: formData.toString()
      });
      const data = await res.json();
      if (res.ok) {
        setToken(data.access_token);
        setErrorMsg('');
      } else {
        setErrorMsg('Credenciales incorrectas');
      }
    } catch (e) {
      setErrorMsg('Error de conexión con la API (Revisa que FastAPI esté corriendo)');
    }
  };

  const fetchDashboard = async () => {
    if (!token) return;
    try {
      const res = await fetch(`${API_URL}/api/dashboard`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      const data = await res.json();
      if (res.ok) {
        setSensorData(data);
      }
    } catch (e) {
      console.log(e);
    }
  };

  useEffect(() => {
    let interval: any;
    if (token) {
      fetchDashboard();
      interval = setInterval(fetchDashboard, 2000); // Polling cada 2s
    }
    return () => clearInterval(interval);
  }, [token]);

  const toggleSecurity = async () => {
    if (!token) return;
    try {
      await fetch(`${API_URL}/api/seguridad/toggle`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      fetchDashboard(); // Refrescar estado inmediatamente
    } catch (e) {
      console.log(e);
    }
  };

  // VISTA DE LOGIN
  if (!token) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.loginCard}>
          <Text style={styles.title}>Barbería 4.0</Text>
          <Text style={styles.subtitle}>Gestión Ambiental Inteligente</Text>
          
          <TextInput
            style={styles.input}
            placeholder="Usuario"
            placeholderTextColor="#888"
            value={username}
            onChangeText={setUsername}
            autoCapitalize="none"
          />
          <TextInput
            style={styles.input}
            placeholder="Contraseña"
            placeholderTextColor="#888"
            secureTextEntry
            value={password}
            onChangeText={setPassword}
          />
          
          {errorMsg ? <Text style={styles.error}>{errorMsg}</Text> : null}
          
          <TouchableOpacity style={styles.button} onPress={handleLogin}>
            <Text style={styles.buttonText}>Ingresar al Sistema</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  // VISTA DEL DASHBOARD
  const snapshotUrl = `${API_URL}/api/video/snapshot?token=${token}&t=${timestamp}`;

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <Text style={styles.header}>Panel de Control</Text>
        
        {/* Sensores Ambientales */}
        <View style={styles.row}>
          <View style={styles.card}>
            <Text style={styles.cardLabel}>🌡️ Temperatura</Text>
            <Text style={styles.cardValue}>{sensorData?.sensores?.temperatura ?? '--'}°C</Text>
          </View>
          <View style={styles.card}>
            <Text style={styles.cardLabel}>💡 Nivel de Luz</Text>
            <Text style={[styles.cardValue, {fontSize: 18}]}>
              {sensorData?.sensores?.luz_porcentaje != null ? `${Math.round(sensorData.sensores.luz_porcentaje)}% ` : '--% '} 
              ({sensorData?.sensores?.luz_oscuridad ? 'OSCURO' : 'OK'})
            </Text>
          </View>
        </View>
        
        {/* Actuadores controlados por los Perceptrones */}
        <View style={styles.row}>
          <View style={[styles.card, sensorData?.actuadores?.luces ? styles.cardActive : null]}>
            <Text style={styles.cardLabel}>🚨 Foco de Emergencia (IA)</Text>
            <Text style={styles.cardValue}>{sensorData?.actuadores?.luces ? 'ENCENDIDO' : 'APAGADO'}</Text>
          </View>
        </View>

        {/* Módulo de Seguridad YOLO */}
        <View style={styles.securityCard}>
          <View style={styles.securityHeader}>
            <Text style={styles.securityTitle}>Visión Artificial (YOLO)</Text>
            <Switch 
              value={alarmaActiva} 
              onValueChange={toggleSecurity}
              trackColor={{ false: '#333', true: '#ff4444' }}
              thumbColor={'#fff'}
            />
          </View>
          <Text style={styles.securityStatus}>
            {alarmaActiva ? 'Cámara Activa - Vigilando Intrusos' : 'Cámara Desactivada'}
          </Text>

          {/* Reproductor de Video en Streaming */}
          <View style={styles.videoContainer}>
            {alarmaActiva ? (
              <Image 
                source={{ uri: snapshotUrl }} 
                style={styles.video} 
                resizeMode="contain"
              />
            ) : (
              <View style={styles.videoPlaceholder}>
                <Text style={styles.placeholderText}>La cámara está apagada por privacidad.</Text>
              </View>
            )}
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#0a0a0a' },
  scroll: { padding: 20 },
  loginCard: {
    flex: 1,
    justifyContent: 'center',
    padding: 30,
  },
  title: { fontSize: 36, fontWeight: '900', color: '#fff', textAlign: 'center', marginBottom: 5, letterSpacing: 1 },
  subtitle: { fontSize: 16, color: '#888', textAlign: 'center', marginBottom: 40, letterSpacing: 0.5 },
  input: {
    backgroundColor: '#1a1a1a',
    color: '#fff',
    borderRadius: 12,
    padding: 18,
    marginBottom: 15,
    fontSize: 16,
    borderWidth: 1,
    borderColor: '#333'
  },
  button: {
    backgroundColor: '#6200ea',
    padding: 18,
    borderRadius: 12,
    alignItems: 'center',
    marginTop: 15,
    shadowColor: '#6200ea',
    shadowOpacity: 0.4,
    shadowRadius: 10,
    elevation: 5
  },
  buttonText: { color: '#fff', fontSize: 16, fontWeight: 'bold', textTransform: 'uppercase' },
  error: { color: '#ff4444', textAlign: 'center', marginBottom: 10, fontSize: 14 },
  
  header: { fontSize: 28, fontWeight: '800', color: '#fff', marginBottom: 25, letterSpacing: 0.5 },
  row: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 15 },
  card: {
    flex: 1,
    backgroundColor: '#151515',
    padding: 20,
    borderRadius: 16,
    marginHorizontal: 6,
    borderWidth: 1,
    borderColor: '#2a2a2a',
    alignItems: 'center',
    shadowColor: '#000',
    shadowOpacity: 0.2,
    shadowRadius: 5,
    elevation: 3
  },
  cardActive: {
    borderColor: '#6200ea',
    backgroundColor: '#1f1338'
  },
  cardLabel: { color: '#888', fontSize: 13, marginBottom: 8, textTransform: 'uppercase', fontWeight: '600' },
  cardValue: { color: '#fff', fontSize: 24, fontWeight: 'bold' },
  
  securityCard: {
    backgroundColor: '#151515',
    padding: 20,
    borderRadius: 16,
    marginHorizontal: 6,
    marginTop: 10,
    borderWidth: 1,
    borderColor: '#2a2a2a',
    shadowColor: '#000',
    shadowOpacity: 0.2,
    shadowRadius: 5,
    elevation: 3
  },
  securityHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  securityTitle: { color: '#fff', fontSize: 20, fontWeight: 'bold' },
  securityStatus: { color: '#888', fontSize: 14, marginTop: 8, marginBottom: 20 },
  videoContainer: {
    width: '100%',
    aspectRatio: 4/3,
    backgroundColor: '#050505',
    borderRadius: 12,
    overflow: 'hidden',
    justifyContent: 'center',
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#222'
  },
  video: { width: '100%', height: '100%' },
  videoPlaceholder: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  placeholderText: { color: '#444', fontSize: 14, fontStyle: 'italic' }
});
